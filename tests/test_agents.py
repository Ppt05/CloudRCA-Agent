"""Offline safety/budget/graph checks; scripted responses are explicitly test fixtures."""

from contextlib import nullcontext
from copy import deepcopy
import json
import asyncio
import time
import unittest
from unittest.mock import patch

import httpx
from pydantic import SecretStr

from backend.agents import ALL_TOOLS, SnapshotTools, investigate, validate_report
from backend.analysis import analyze_input
from backend.auth import password_hash, verify_password
from backend.config import Settings
from backend.database import AnalysisCancelled
from backend.llm import Budget, BudgetExceeded, ModelCalls, ProviderUnavailable, safe_content, _request
from scripts.demo_request import demo_request


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.payload = demo_request()
        self.correlation = analyze_input(self.payload)
        self.budget = Budget()
        self.events = []
        self.tools = SnapshotTools(self.correlation, self.payload, self.budget, nullcontext,
                                   lambda *args: self.events.append(args))

    def test_ten_read_only_tools_scope_validation_and_source_content(self):
        self.assertEqual(len(ALL_TOOLS), 10)
        self.assertEqual(self.tools.call('shell', {}, ALL_TOOLS)['error'], 'tool_not_allowed')
        self.assertIn('error', self.tools.call('search_logs', {'service': 'not-observed'}, ALL_TOOLS))
        self.assertIn('error', self.tools.call('query_metric', {'metric_key': 'arbitrary-promql'}, ALL_TOOLS))
        self.assertIn('error', self.tools.call('get_k8s_events', {'namespace': 'kube-system'}, ALL_TOOLS))
        self.assertIn('error', self.tools.call('find_traces', {'start': 0, 'end': 99_000_000_000}, ALL_TOOLS))
        for name in ALL_TOOLS:
            args = {'evidence_id': next(eid for eid,v in self.correlation['evidence'].items() if v.get('scope')=='W')} if name == 'get_evidence' \
                else {'service': 'checkout'} if name == 'get_neighbors' else {}
            result = self.tools.call(name, args, ALL_TOOLS)
            self.assertNotIn('error', result)
        result = self.tools.call('search_logs', {}, ALL_TOOLS)
        self.assertTrue(result['items'])
        self.assertIn('body', result['items'][0])
        self.assertIn('evidence_id', result['items'][0])

    def test_validator_drops_wrong_scope_and_ids_and_rejects_score_as_causal_proof(self):
        registry = self.correlation['evidence']
        eid = next(key for key,value in registry.items() if value.get('scope')=='W' and value['source']=='jaeger_snapshot')
        draft = {'summary': {'text':'Observed error', 'evidence_ids':[eid]},
                 'root_cause': {'text':'Hypothesis', 'evidence_ids':[eid], 'service':'checkout', 'mechanism':'unknown', 'confidence':'high'},
                 'propagation':[{'text':'invented','evidence_ids':['ev:missing']}], 'alternatives':[], 'gaps':[], 'next_steps':[]}
        report, problems = validate_report(draft, registry, self.tools.services)
        self.assertEqual(report['propagation'], [])
        self.assertEqual(report['root_cause']['confidence'], 'low')
        self.assertTrue(problems)
        draft['root_cause']['evidence_ids'] = ['ev:missing']
        self.assertIsNone(validate_report(draft, registry, self.tools.services)[0]['root_cause'])
        draft['root_cause'].update(service=None, evidence_ids=[eid])
        self.assertIsNotNone(validate_report(draft, registry, self.tools.services)[0]['root_cause'])

    def test_real_langgraph_visits_four_roles_with_explicit_scripted_fixture(self):
        replies = [{'hypotheses':[]}, {'findings':[{'hypothesis_id':'H1','verdict':'supports','text':'t','evidence_ids':[]}]},
                   {'findings':[]},
                   {'summary':{'text':'No conclusion','evidence_ids':[]}, 'root_cause':None,
                    'propagation':[], 'alternatives':[], 'gaps':[], 'next_steps':[]}]
        class FixtureCalls:
            budget = Budget()
            def ask(self, role, messages, **kwargs):
                self.budget.reserve_llm({'messages':messages})
                return {'role':'assistant','content':json.dumps(replies.pop(0))}
        report = investigate(self.payload, self.correlation, FixtureCalls(), self.tools, lambda *args: self.events.append(args))
        self.assertEqual([event[1] for event in self.events if event[0]=='agent'], ['coordinator','trace','logs_context','synthesizer'])
        self.assertEqual(report['budget']['llm_calls'], 4)
        self.assertTrue(report['validation']['citation_integrity_checked'])

    def test_redaction_preserves_citation_identity_even_inside_json_messages(self):
        eid = 'ev:log:flagd-index/10.20.30.40'
        value = {'nested': {'evidence_ids': [eid], 'body': 'peer=10.20.30.40 token=synthetic-secret paymentFailure'}}
        cleaned = json.loads(safe_content(json.dumps(value)))
        self.assertEqual(cleaned['nested']['evidence_ids'], [eid])
        self.assertNotIn('10.20.30.40', cleaned['nested']['body'])
        self.assertNotIn('synthetic-secret', cleaned['nested']['body'])
        self.assertNotIn('paymentFailure', cleaned['nested']['body'])
        labelled = {'feature_flag.name':'unknown-label', 'ground_truth':{'service':'answer-service'},
                    'tags':[{'key':'feature_flag.variant','value':'unknown-variant'}],
                    'body':'feature_flag.name=unknown-in-body scenario_id=held-out-label'}
        wire = json.dumps(safe_content(labelled))
        for hidden in ('unknown-label','answer-service','unknown-variant','unknown-in-body','held-out-label'):
            self.assertNotIn(hidden, wire)

    def test_invalid_agent_json_shape_becomes_partial_without_worker_crash(self):
        class FixtureCalls:
            budget = Budget()
            def ask(self, *args, **kwargs):
                return {'content': '[1, 2]'}
        result = investigate(self.payload, self.correlation, FixtureCalls(), self.tools, lambda *args:None)
        self.assertIsNone(result['root_cause'])
        self.assertIn('agent_output_invalid', result['gaps'])

    def test_budgets_fail_before_exceeding_limits(self):
        for budget in (Budget(llm_calls=12), Budget(input_bytes=90_000), Budget(started=time.monotonic()-301)):
            with self.assertRaises(BudgetExceeded):
                budget.reserve_llm({'prompt':'test'})
        with self.assertRaises(BudgetExceeded):
            Budget(tool_calls=30).reserve_tool()

    def test_outbound_redaction_and_record_replay_never_expose_key_or_call_network(self):
        saved = []
        key = 'synthetic-provider-secret'
        settings = Settings(groq_api_key=SecretStr(key))
        messages = [{'role':'user','content':'peer=10.1.2.3 token=synthetic-input feature_flag.paymentFailure'}]
        def save(role, digest, response, usage, error, provider, model):
            saved.append({'role':role,'request_hash':digest,'response':response,'usage':usage,'error_code':error,'provider':provider,'model':model})
        def post(url, **kwargs):
            wire = json.dumps(kwargs['json'])
            self.assertNotIn('10.1.2.3', wire)
            self.assertNotIn('synthetic-input', wire)
            self.assertNotIn('paymentFailure', wire)
            self.assertNotIn(key, wire)
            return httpx.Response(200, json={'choices':[{'message':{'role':'assistant','content':'{"ok":true}'}}], 'usage':{'prompt_tokens':5}})
        with patch('backend.llm._request', side_effect=post) as network:
            response = ModelCalls(settings, Budget(), nullcontext, save).ask('test', messages)
            self.assertEqual(network.call_count, 1)
        self.assertNotIn(key, json.dumps(saved))
        with patch('backend.llm._request') as network:
            with self.assertRaises(ProviderUnavailable):
                ModelCalls(settings,Budget(),nullcontext,save).ask('test',[
                    {'role':'user','content':json.dumps({'evidence_ids':['ev:log:flagd-index/1']})}])
            network.assert_not_called()
        with patch('backend.llm._request', side_effect=AssertionError('Replay must not call network')):
            replay = ModelCalls(Settings(), Budget(), nullcontext, lambda *args: None, saved)
            self.assertEqual(replay.ask('test', messages), response)
            with self.assertRaises(ProviderUnavailable):
                ModelCalls(Settings(), Budget(), nullcontext, lambda *args:None, saved).ask('test', [{'role':'user','content':'different'}])

    def test_retry_is_bounded_and_replay_preserves_failed_attempts(self):
        saved = []
        def save(role,digest,response,usage,error,provider,model):
            saved.append(dict(role=role,request_hash=digest,response=response,usage=usage,error_code=error,provider=provider,model=model))
        replies = [httpx.Response(503), httpx.Response(200,json={'choices':[{'message':{'role':'assistant','content':'{}'}}]})]
        messages = [{'role':'user','content':'test'}]
        calls = ModelCalls(Settings(groq_api_key=SecretStr('synthetic-key')), Budget(), nullcontext, save)
        with patch('backend.llm._request', side_effect=replies), patch('backend.llm.time.sleep'):
            expected = calls.ask('test',messages)
        self.assertEqual(calls.budget.llm_calls, 2)
        with patch('backend.llm._request', side_effect=AssertionError('network forbidden')):
            replay = ModelCalls(Settings(),Budget(),nullcontext,lambda *args:None,saved)
            self.assertEqual(replay.ask('test',messages),expected)
            self.assertEqual(replay.budget.llm_calls,2)

    def test_groq_429_waits_for_reported_reset_then_succeeds(self):
        saved = []
        ok = httpx.Response(200, json={'choices': [{'message': {'role': 'assistant', 'content': '{}'}}]})
        replies = [httpx.Response(429, headers={'retry-after': '7'}),
                   httpx.Response(429, headers={'x-ratelimit-reset-tokens': '1m2.5s'}), ok]
        calls = ModelCalls(Settings(groq_api_key=SecretStr('synthetic-key')), Budget(limit_s=900), nullcontext,
                           lambda *args: saved.append(args[4]))
        with patch('backend.llm._request', side_effect=replies), patch('backend.llm.time.sleep') as sleep:
            self.assertEqual(calls.ask('test', [{'role': 'user', 'content': 'test'}]), {'role': 'assistant', 'content': '{}'})
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [7.0, 60.0])  # second capped at 60 s
        self.assertEqual(calls.budget.llm_calls, 1)  # waits are released from the call budget
        self.assertEqual(calls.budget.rate_limit_waits, 2)
        self.assertEqual(saved, [None])

    def test_groq_429_more_than_four_times_is_quota_exhausted(self):
        calls = ModelCalls(Settings(groq_api_key=SecretStr('synthetic-key')), Budget(limit_s=900), nullcontext,
                           lambda *args: None)
        with patch('backend.llm._request', side_effect=[httpx.Response(429, headers={'retry-after': '1'})] * 5) as network, \
                patch('backend.llm.time.sleep'):
            with self.assertRaisesRegex(ProviderUnavailable, 'quota_exhausted'):
                calls.ask('test', [{'role': 'user', 'content': 'test'}])
        self.assertEqual(network.call_count, 5)

    def test_payment_required_and_non_groq_429_do_not_wait(self):
        for provider_settings, role, code in (
                (Settings(groq_api_key=SecretStr('synthetic-groq')), 'test', 402),
                (Settings(gemini_api_key=SecretStr('synthetic-gemini'),  # no Groq key: no fallback target
                          gemini_model='gemini-4-hydrogen'), 'coordinator', 429)):
            with patch('backend.llm._request', side_effect=[httpx.Response(code, headers={'retry-after': '1'})]) as network, \
                    patch('backend.llm.time.sleep') as sleep:
                with self.assertRaises(ProviderUnavailable):
                    ModelCalls(provider_settings, Budget(), nullcontext, lambda *args: None).ask(role, [{'role': 'user', 'content': 't'}])
            self.assertEqual(network.call_count, 1)
            sleep.assert_not_called()

    def test_session_seconds_env_overrides_default(self):
        with patch.dict('os.environ', {'CLOUDRCA_SESSION_SECONDS': '900'}):
            self.assertEqual(Budget().limit_s, 900.0)
        with patch.dict('os.environ', {'CLOUDRCA_SESSION_SECONDS': ''}):
            self.assertEqual(Budget().limit_s, 300.0)

    def test_cancellation_gate_prevents_network_and_tool_start(self):
        def cancelled():
            raise AnalysisCancelled()
        with patch('backend.llm._request') as network:
            calls = ModelCalls(Settings(groq_api_key=SecretStr('synthetic-key')),Budget(),cancelled,lambda *args:None)
            with self.assertRaises(AnalysisCancelled):
                calls.ask('test',[{'role':'user','content':'test'}])
            network.assert_not_called()
        self.tools.gate = cancelled
        with self.assertRaises(AnalysisCancelled):
            self.tools.call('search_logs',{},ALL_TOOLS)
        self.assertEqual(self.budget.tool_calls,0)

    def test_password_hash_is_salted_and_verification_is_exact(self):
        first = password_hash('synthetic-password')
        self.assertNotEqual(first,password_hash('synthetic-password'))
        self.assertTrue(verify_password('synthetic-password',first))
        self.assertFalse(verify_password('wrong',first))

    def test_demo_mixed_routes_each_role_to_its_model_and_key(self):
        saved = []
        settings = Settings(groq_api_key=SecretStr('synthetic-groq'), openrouter_api_key=SecretStr('synthetic-openrouter'),
                            openrouter_api_key_2=SecretStr('synthetic-openrouter-two'),
                            gemini_api_key=SecretStr('synthetic-gemini'), gemini_model='gemini-4-hydrogen')
        def post(url, **kwargs):
            request = kwargs['json']
            for secret in ('synthetic-groq', 'synthetic-openrouter', 'synthetic-gemini'):
                self.assertNotIn(secret, json.dumps(request))
            if url.startswith('https://openrouter.ai/'):
                self.assertEqual(request['provider']['max_price'], {'prompt':0,'completion':0})
                self.assertFalse(request['provider']['allow_fallbacks'])
                self.assertNotIn('reasoning_effort', request)
                self.assertNotIn('max_completion_tokens', request)
                if request['model'] == 'nvidia/nemotron-3.5-super-vl:free':
                    self.assertEqual(kwargs['headers']['Authorization'], 'Bearer synthetic-openrouter')
                    self.assertEqual(request['response_format'], {'type':'json_object'})
                else:
                    # The Ultra model has no JSON mode: no response_format, reasoning allowed, JSON parsed from text.
                    self.assertEqual(request['model'], 'nvidia/nemotron-3-ultra-550b-a55b:free')
                    self.assertEqual(kwargs['headers']['Authorization'], 'Bearer synthetic-openrouter-two')
                    self.assertNotIn('response_format', request)
                    self.assertTrue(request['reasoning']['enabled'])
                    return httpx.Response(200,json={'choices':[{'message':{'role':'assistant','content':'Here:\n```json\n{"a": 1}\n```'}}]})
            elif url.startswith('https://generativelanguage.googleapis.com/'):
                self.assertEqual(url, 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions')
                self.assertEqual(request['model'], 'gemini-4-hydrogen')
                self.assertEqual(kwargs['headers']['Authorization'], 'Bearer synthetic-gemini')
                self.assertEqual(request['max_tokens'], 4096)
                self.assertEqual(request['reasoning_effort'], 'low')
                self.assertEqual(request['response_format'], {'type':'json_object'})
                self.assertNotIn('provider', request)
                self.assertNotIn('tools', request)
                self.assertNotIn('max_completion_tokens', request)
            else:
                self.assertEqual(request['model'], 'openai/gpt-oss-120b')
                self.assertEqual(kwargs['headers']['Authorization'], 'Bearer synthetic-groq')
            return httpx.Response(200,json={'choices':[{'message':{'role':'assistant','content':'{}','reasoning_details':[{'text':'not stored'}]}}]})
        client = ModelCalls(settings,Budget(),nullcontext,lambda *args:saved.append(args))
        with patch('backend.llm._request',side_effect=post):
            replies = [client.ask(role,[{'role':'user','content':'Return JSON'}])
                       for role in ('coordinator','trace','logs_context','synthesizer','synthesizer_repair')]
            client.ask('b2',[{'role':'user','content':'Return JSON'}])  # key 2 used twice: Groq takes over
        self.assertEqual(json.loads(replies[3]['content']), {'a': 1})
        self.assertEqual([item[-2] for item in saved],['gemini','groq','openrouter','openrouter_2','openrouter_2','groq'])
        self.assertEqual(client.budget.fallbacks[0]['reason'], 'openrouter_2_session_budget_exhausted')
        self.assertEqual(saved[3][-1], 'nvidia/nemotron-3-ultra-550b-a55b:free')
        self.assertNotIn('reasoning_details',json.dumps(saved))

    def test_ultra_reply_without_json_is_a_recorded_provider_fault(self):
        saved = []
        settings = Settings(openrouter_api_key_2=SecretStr('synthetic-openrouter-two'))
        reply = httpx.Response(200, json={'choices':[{'message':{'role':'assistant','content':'I think the cause is payment.'}}]})
        with patch('backend.llm._request', return_value=reply):
            with self.assertRaisesRegex(ProviderUnavailable, 'openrouter_2_json_unparseable'):
                ModelCalls(settings,Budget(),nullcontext,lambda *args:saved.append(args)).ask('synthesizer',[{'role':'user','content':'x'}])
        self.assertEqual(saved[-1][4:6], ('openrouter_2_json_unparseable', 'openrouter_2'))

    def test_missing_openrouter_key_without_groq_key_stops_and_legacy_groq_cassette_replays(self):
        with patch('backend.llm._request') as network:
            with self.assertRaisesRegex(ProviderUnavailable,'openrouter_2_key_not_configured'):
                ModelCalls(Settings(),Budget(),nullcontext,lambda *args:None).ask('synthesizer',[])
            with self.assertRaisesRegex(ProviderUnavailable,'openrouter_key_not_configured'):
                ModelCalls(Settings(),Budget(),nullcontext,lambda *args:None).ask('logs_context',[])
            network.assert_not_called()
        from hashlib import sha256
        messages=[{'role':'user','content':'Return JSON'}]
        request={'model':'openai/gpt-oss-120b','messages':messages,'temperature':0,'reasoning_effort':'low',
                 'max_completion_tokens':1000,'response_format':{'type':'json_object'}}
        cassette=[{'role':'synthesizer','request_hash':sha256(json.dumps(request,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),
                   'response':{'content':'{}'},'usage':{},'error_code':None}]
        with patch('backend.llm._request',side_effect=AssertionError('No network')):
            self.assertEqual(ModelCalls(Settings(),Budget(),nullcontext,lambda *args:None,cassette).ask('synthesizer',messages),{'content':'{}'})

    def test_openrouter_quota_stops_immediately_without_retrying_openrouter(self):
        calls = ModelCalls(Settings(openrouter_api_key=SecretStr('synthetic-router')),
                           Budget(),nullcontext,lambda *args:None)
        with patch('backend.llm._request',return_value=httpx.Response(429)) as network, patch('backend.llm.time.sleep'):
            with self.assertRaisesRegex(ProviderUnavailable,'quota_exhausted'):
                calls.ask('logs_context',[{'role':'user','content':'Return JSON'}])
            self.assertEqual(network.call_count,1)
            self.assertTrue(all(args.args[0].startswith('https://openrouter.ai/') for args in network.call_args_list))
        self.assertEqual(calls.budget.openrouter_calls,1)

    def test_demo_mixed_falls_back_to_groq_for_each_provider_and_records_it(self):
        settings = Settings(groq_api_key=SecretStr('synthetic-groq'), openrouter_api_key=SecretStr('synthetic-router'),
                            openrouter_api_key_2=SecretStr('synthetic-router-two'),
                            gemini_api_key=SecretStr('synthetic-gemini'), gemini_model='gemini-4-hydrogen')
        ok = httpx.Response(200, json={'choices':[{'message':{'content':'{"ok": true}'}}]})
        cases = (('coordinator', 'gemini', httpx.Response(503), 'gemini_http_503'),
                 ('logs_context', 'openrouter', httpx.Response(402), 'payment_required'),
                 ('synthesizer', 'openrouter_2', httpx.Response(200, json={'choices':[{'message':{'content':'no json here'}}]}),
                  'openrouter_2_json_unparseable'))
        for role, provider, failure, reason in cases:
            with self.subTest(provider=provider):
                saved = []
                calls = ModelCalls(settings, Budget(), nullcontext, lambda *args: saved.append(args))
                def post(url, **kwargs):
                    return ok if url.startswith('https://api.groq.com/') else failure
                with patch('backend.llm._request', side_effect=post), patch('backend.llm.time.sleep'):
                    self.assertEqual(json.loads(calls.ask(role, [{'role':'user','content':'Return JSON'}])['content']), {'ok': True})
                self.assertEqual(saved[-1][-2:], ('groq', 'openai/gpt-oss-120b'))
                self.assertEqual(saved[-1][3]['fallback_from'], provider)
                self.assertEqual(saved[0][4:6], (reason, provider))
                self.assertEqual(calls.budget.fallbacks, [{'role': role, 'from': provider, 'reason': reason}])

    def test_single_groq_never_falls_back_and_security_rejections_never_fall_back(self):
        settings = Settings(groq_api_key=SecretStr('synthetic-groq'), openrouter_api_key=SecretStr('synthetic-router'),
                            llm_profile='single_groq')
        with patch('backend.llm._request', return_value=httpx.Response(402)) as network:
            with self.assertRaisesRegex(ProviderUnavailable, 'payment_required'):
                ModelCalls(settings, Budget(), nullcontext, lambda *args: None).ask('synthesizer', [{'role':'user','content':'x'}])
            self.assertTrue(all(args.args[0].startswith('https://api.groq.com/') for args in network.call_args_list))
        mixed = Settings(groq_api_key=SecretStr('synthetic-groq'), openrouter_api_key=SecretStr('synthetic-router'))
        with patch('backend.llm._request') as network:
            with self.assertRaisesRegex(ProviderUnavailable, 'credential_in_input_rejected'):
                ModelCalls(mixed, Budget(), nullcontext, lambda *args: None).ask('logs_context', [{'role':'user','content':'synthetic-router'}])
            network.assert_not_called()

    def test_fallback_is_reported_in_gaps_and_budget(self):
        settings = Settings(groq_api_key=SecretStr('synthetic-groq'), gemini_api_key=SecretStr('synthetic-gemini'),
                            gemini_model='gemini-4-hydrogen', openrouter_api_key=SecretStr('synthetic-router'),
                            openrouter_api_key_2=SecretStr('synthetic-router-two'))
        budget = Budget()
        calls = ModelCalls(settings, budget, nullcontext, lambda *args: None)
        tools = SnapshotTools(self.correlation, self.payload, budget, nullcontext, lambda *args: None)
        replies = {'coordinator': {'hypotheses': []}, 'synthesizer': {'summary': {'text': 's', 'evidence_ids': []}, 'root_cause': None,
                   'propagation': [], 'alternatives': [], 'gaps': [], 'next_steps': []}}
        def post(url, **kwargs):
            if url.startswith('https://generativelanguage.googleapis.com/'):
                return httpx.Response(503)
            system = kwargs['json']['messages'][0]['content']
            content = (replies['coordinator'] if system.startswith('You investigate') and 'Propose' in system else replies['synthesizer'] if 'RCA JSON' in system
                       else {'findings': [{'hypothesis_id': 'H1', 'verdict': 'supports', 'text': 't', 'evidence_ids': []}]})
            return httpx.Response(200, json={'choices':[{'message':{'content':json.dumps(content)}}]})
        with patch('backend.llm._request', side_effect=post), patch('backend.llm.time.sleep'):
            report = investigate(self.payload, self.correlation, calls, tools, lambda *args: None)
        self.assertIsNone(report.get('incomplete_reason'))
        self.assertIn('llm_fallback:coordinator:gemini->groq', report['gaps'])
        self.assertEqual(report['budget']['llm_fallbacks'], [{'role': 'coordinator', 'from': 'gemini', 'reason': 'gemini_http_503'}])

    def test_quota_and_payment_errors_stop_graph_without_retry_or_downstream_calls(self):
        settings = Settings(groq_api_key=SecretStr('synthetic-groq'), openrouter_api_key=SecretStr('synthetic-router'),
                            openrouter_api_key_2=SecretStr('synthetic-router-two'),
                            gemini_api_key=SecretStr('synthetic-gemini'), gemini_model='gemini-4-hydrogen')
        # Gemini/OpenRouter errors fall back to Groq in demo_mixed (see the fallback tests); Groq has no fallback.
        for provider in ('groq',):
            for status, reason in ((429, 'quota_exhausted'), (402, 'payment_required')):
                if provider == 'groq' and status == 429:
                    continue  # groq 429 now waits for its reset window: see test_groq_429_* tests
                with self.subTest(provider=provider, status=status):
                    budget, saved, events = Budget(), [], []
                    calls = ModelCalls(settings, budget, nullcontext, lambda *args: saved.append(args))
                    tools = SnapshotTools(self.correlation, self.payload, budget, nullcontext,
                                          lambda *args: events.append(args))
                    success = lambda content: httpx.Response(200, json={'choices':[{'message':{'content':json.dumps(content)}}]})
                    before_error = {'gemini':[], 'groq':[{'hypotheses':[]}],
                                    'openrouter':[{'hypotheses':[]}, {'findings':[]}],
                                    'openrouter_2':[{'hypotheses':[]}, {'findings':[]}, {'findings':[]}]}[provider]
                    replies = [success(value) for value in before_error]
                    replies += [httpx.Response(status, headers={'retry-after':'60'})]
                    with patch('backend.llm._request', side_effect=replies) as network, patch('backend.llm.time.sleep') as sleep:
                        report = investigate(self.payload, self.correlation, calls, tools, lambda *args: events.append(args))
                    self.assertIn(reason, report['gaps'])
                    self.assertIsNone(report['root_cause'])
                    self.assertEqual(network.call_count, len(before_error) + 1)
                    self.assertEqual(saved[-1][4:6], (reason, provider))
                    self.assertEqual([event[1] for event in events if event[0]=='agent'],
                                     ['coordinator','trace','logs_context','synthesizer'][:len(before_error)+1])
                    sleep.assert_not_called()

    def test_missing_gemini_config_never_reaches_gemini_and_falls_back_to_groq(self):
        ok = httpx.Response(200, json={'choices':[{'message':{'content':'{}'}}]})
        for settings, reason in (
            (Settings(groq_api_key=SecretStr('synthetic-groq')), 'gemini_model_not_configured'),
            (Settings(gemini_model='gemini-4-hydrogen', groq_api_key=SecretStr('synthetic-groq')), 'gemini_key_not_configured')):
            with self.subTest(reason=reason), patch('backend.llm._request', return_value=ok) as network:
                calls = ModelCalls(settings,Budget(),nullcontext,lambda *args:None)
                calls.ask('coordinator', [])
                self.assertTrue(all(args.args[0].startswith('https://api.groq.com/') for args in network.call_args_list))
                self.assertEqual(calls.budget.fallbacks[0]['reason'], reason)
            with self.subTest(reason=reason, groq=False), patch('backend.llm._request') as network:
                with self.assertRaisesRegex(ProviderUnavailable, reason):
                    ModelCalls(settings.model_copy(update={'groq_api_key': None}),Budget(),nullcontext,lambda *args:None).ask('coordinator', [])
                network.assert_not_called()

    def test_gemini_record_replays_original_model_without_keys_after_config_changes(self):
        saved = []
        def save(role, digest, response, usage, error, provider, model):
            saved.append(dict(role=role,request_hash=digest,response=response,usage=usage,error_code=error,provider=provider,model=model))
        settings = Settings(gemini_api_key=SecretStr('synthetic-gemini'), gemini_model='gemini-4-hydrogen')
        messages = [{'role':'user','content':'Return JSON hypotheses'}]
        response = httpx.Response(200,json={'model':'gemini-4-hydrogen',
                                          'choices':[{'message':{'content':'{"hypotheses":[]}', 'reasoning_details':['private']}}],
                                          'usage':{'total_tokens':25}})
        with patch('backend.llm._request',return_value=response):
            expected = ModelCalls(settings,Budget(),nullcontext,save).ask('coordinator',messages,limit=800)
        self.assertEqual(saved[0]['provider'], 'gemini')
        self.assertEqual(saved[0]['model'], 'gemini-4-hydrogen')
        self.assertNotIn('private',json.dumps(saved))
        for model in (None, 'gemini-configured-model'):
            with patch('backend.llm._request',side_effect=AssertionError('No replay network')):
                replay = ModelCalls(Settings(gemini_model=model),Budget(),nullcontext,lambda *args:None,saved)
                self.assertEqual(replay.ask('coordinator',messages,limit=800), expected)
        with patch('backend.llm._request') as network:
            with self.assertRaisesRegex(ProviderUnavailable,'credential_in_input_rejected'):
                ModelCalls(settings,Budget(),nullcontext,lambda *args:None).ask('coordinator',
                    [{'role':'user','content':json.dumps({'evidence_ids':['synthetic-gemini']})}])
            network.assert_not_called()

    def test_legacy_quota_retry_cassette_replays_without_network(self):
        from hashlib import sha256
        messages = [{'role':'user','content':'Return JSON'}]
        request = {'model':'openai/gpt-oss-120b','messages':messages,'temperature':0,'reasoning_effort':'low',
                   'max_completion_tokens':1000,'response_format':{'type':'json_object'}}
        record = {'role':'coordinator', 'request_hash':sha256(json.dumps(request,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),
                  'usage':{}, 'response':None, 'error_code':'quota_exhausted'}
        cassette = [record, {**record, 'error_code':None, 'response':{'content':'{}'}}]
        with patch('backend.llm._request', side_effect=AssertionError('No network')):
            calls = ModelCalls(Settings(),Budget(),nullcontext,lambda *args:None,cassette)
            self.assertEqual(calls.ask('coordinator',messages), {'content':'{}'})
            self.assertEqual(calls.budget.llm_calls,2)

    def test_gemini_truncation_is_explicit_without_retry_and_legacy_cap_replays(self):
        from hashlib import sha256
        settings = Settings(gemini_api_key=SecretStr('synthetic-gemini'),gemini_model='gemini-4-hydrogen')
        messages = [{'role':'user','content':'Return JSON'}]
        saved = []
        def save(role,digest,response,usage,error,provider,model):
            saved.append(dict(role=role,request_hash=digest,response=response,usage=usage,error_code=error,provider=provider,model=model))
        response = httpx.Response(200,json={'choices':[{'finish_reason':'length','message':{'content':'{"hypotheses":['}}]})
        with patch('backend.llm._request',return_value=response) as network, patch('backend.llm.time.sleep') as sleep:
            with self.assertRaisesRegex(ProviderUnavailable,'gemini_output_truncated'):
                ModelCalls(settings,Budget(),nullcontext,save).ask('coordinator',messages,limit=800)
            self.assertEqual(network.call_count,1)
            self.assertEqual(network.call_args.kwargs['json']['max_tokens'],4096)
            sleep.assert_not_called()
        self.assertEqual(saved[0]['usage']['request_max_tokens'],4096)
        with patch('backend.llm._request',side_effect=AssertionError('No network')):
            with self.assertRaisesRegex(ProviderUnavailable,'gemini_output_truncated'):
                ModelCalls(Settings(),Budget(),nullcontext,lambda *args:None,saved).ask('coordinator',messages,limit=800)
            old_request={'model':'gemini-4-hydrogen','messages':messages,'temperature':0,'response_format':{'type':'json_object'},'reasoning_effort':'low','max_tokens':800}
            old_record={**saved[0],'request_hash':sha256(json.dumps(old_request,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),
                        'usage':{},'error_code':None,'response':{'content':'{}'}}
            self.assertEqual(ModelCalls(Settings(),Budget(),nullcontext,lambda *args:None,[old_record]).ask('coordinator',messages,limit=800),{'content':'{}'})

    def test_gemini_failed_calls_replay_request_cap_including_early_error_cassettes(self):
        settings = Settings(gemini_api_key=SecretStr('synthetic-gemini'),gemini_model='gemini-4-hydrogen')
        messages = [{'role':'user','content':'Return JSON'}]
        for status,reason,attempts in ((429,'quota_exhausted',1),(503,'gemini_http_503',3)):
            with self.subTest(status=status):
                saved=[]
                def save(role,digest,response,usage,error,provider,model):
                    saved.append(dict(role=role,request_hash=digest,response=response,usage=usage,error_code=error,provider=provider,model=model))
                with patch('backend.llm._request',return_value=httpx.Response(status)) as network, patch('backend.llm.time.sleep'):
                    with self.assertRaisesRegex(ProviderUnavailable,reason):
                        ModelCalls(settings,Budget(),nullcontext,save).ask('coordinator',messages,limit=800)
                    self.assertEqual(network.call_count,attempts)
                self.assertTrue(all(row['usage']['request_max_tokens']==4096 for row in saved))
                for cassette in (saved,[{**row,'usage':{}} for row in saved]):
                    with patch('backend.llm._request',side_effect=AssertionError('No replay network')):
                        calls=ModelCalls(Settings(),Budget(),nullcontext,lambda *args:None,cassette)
                        with self.assertRaisesRegex(ProviderUnavailable,reason):
                            calls.ask('coordinator',messages,limit=800)
                        self.assertEqual(calls.budget.llm_calls,attempts)

    def test_http_request_has_an_absolute_deadline(self):
        async def slow(*args, **kwargs):
            await asyncio.sleep(2)
        started = time.monotonic()
        with patch('backend.llm.httpx.AsyncClient.post', side_effect=slow), self.assertRaises(TimeoutError):
            _request('https://unused.invalid', headers={}, json={}, timeout=.05)
        self.assertLess(time.monotonic()-started, 1)


if __name__ == '__main__':
    unittest.main()


class PayloadBoundTests(unittest.TestCase):
    """Spec section 6: bounded LLM payloads for real snapshots."""

    def _wide_trace_tools(self):
        from backend.schemas import SnapshotAnalysisInput
        from tests.test_capture import span
        tid, start = 'f' * 32, 1_800_000_000_000_000
        spans = [span(tid, f'{1:016x}', start)]
        spans += [span(tid, f'{i:016x}', start + i, parent=f'{1:016x}') for i in range(2, 121)]
        spans.append(span(tid, f'{200:016x}', start + 200, parent=f'{2:016x}'))
        spans.append(span(tid, f'{201:016x}', start + 201, parent=f'{200:016x}', error=True))
        payload = SnapshotAnalysisInput.model_validate({
            'data_origin': 'synthetic', 'window': [start, start + 600_000_000], 'baseline': None,
            'snapshot': {'data': [{'traceID': tid, 'spans': spans,
                                   'processes': {'p1': {'serviceName': 'cart', 'tags': [{'key': 'host', 'value': 'x'}]}}}]}})
        correlation = analyze_input(payload)
        return SnapshotTools(correlation, payload, Budget(), nullcontext, lambda *args: None), tid

    def test_get_trace_returns_error_path_only_capped_50(self):
        tools, tid = self._wide_trace_tools()
        result = tools.call('get_trace', {'trace_id': tid}, ALL_TOOLS)
        ids = {item['span_id'] for item in result['items']}
        self.assertEqual(ids, {f'{1:016x}', f'{2:016x}', f'{200:016x}', f'{201:016x}'})
        self.assertTrue(result['truncated'])
        self.assertEqual(result['total'], 122)

    def test_get_trace_without_errors_keeps_first_50_by_start(self):
        tools, tid = self._wide_trace_tools()
        for record in tools.correlation['evidence'].values():
            record['error_marked'] = False
        result = tools.call('get_trace', {'trace_id': tid}, ALL_TOOLS)
        self.assertEqual(len(result['items']), 50)
        self.assertEqual(result['items'][0]['span_id'], f'{1:016x}')

    def test_llm_bound_tool_items_have_no_process_tags(self):
        tools, tid = self._wide_trace_tools()
        wire = json.dumps(tools.call('get_trace', {'trace_id': tid}, ALL_TOOLS))
        wire += json.dumps(tools.call('find_traces', {}, ALL_TOOLS))
        self.assertNotIn('process_tags', wire)

    def test_overview_limited_to_top5(self):
        from backend.agents import build_overview
        rows = [{'service': f's{i:02d}', 'score': None, 'partial_score': i / 100,
                 'components': {'E_own': {'raw_value': 1, 'missing_reason': None, 'evidence_ids': []}}}
                for i in range(15)]
        correlation = {'b1': {'services': rows, 'ranking': [{'service': 's14'}, {'service': 's13'}]},
                       'gaps': []}
        overview = build_overview(correlation, demo_request())
        names = [row['service'] for row in overview['services']]
        self.assertEqual(len(names), 5)
        self.assertEqual(names[:3], ['s14', 's13', 's12'])

    def test_overview_gaps_are_counted_not_listed(self):
        from backend.agents import build_overview
        gaps = [{'reason': 'no_service_pod_time_match', 'log': i} for i in range(3000)] + [{'reason': 'logs_truncated'}]
        correlation = {'b1': {'services': [], 'ranking': []}, 'gaps': gaps}
        overview = build_overview(correlation, demo_request())
        self.assertEqual(overview['gaps'], [{'reason': 'no_service_pod_time_match', 'count': 3000},
                                            {'reason': 'logs_truncated', 'count': 1}])
        self.assertLess(len(json.dumps(overview)), 1000)

    def test_repair_receives_only_cited_and_checked_ids(self):
        payload = demo_request()
        correlation = analyze_input(payload)
        tools = SnapshotTools(correlation, payload, Budget(), nullcontext, lambda *args: None)
        registry = correlation['evidence']
        cited = next(k for k, v in registry.items() if v.get('scope') == 'W' and v['source'] == 'jaeger_snapshot')
        bad_draft = {'summary': {'text': 's', 'evidence_ids': []}, 'root_cause': None,
                     'propagation': [{'text': 'p', 'evidence_ids': ['ev:invented']}], 'alternatives': [],
                     'gaps': [], 'next_steps': []}
        replies = [{'hypotheses': []}, {'findings': [{'hypothesis_id': 'H1', 'verdict': 'supports', 'text': 't',
                                                      'evidence_ids': [cited]}]},
                   {'findings': []}, bad_draft, {**bad_draft, 'propagation': []}]
        seen = {}

        class FixtureCalls:
            budget = Budget()

            def ask(self, role, messages, **kwargs):
                self.budget.reserve_llm({'messages': messages})
                seen[role] = json.loads(messages[1]['content'])
                return {'role': 'assistant', 'content': json.dumps(replies.pop(0))}
        investigate(payload, correlation, FixtureCalls(), tools, lambda *args: None)
        allowed = seen['synthesizer_repair']['allowed_evidence_ids']
        self.assertIn(cited, allowed)
        self.assertLess(len(allowed), len(registry))
        self.assertTrue(set(allowed) <= {cited} | set(seen['synthesizer']['checked_evidence']))


class _BigTools:
    """Live-sized tool outputs (caps of SnapshotTools) to bound what each agent is sent."""

    def __init__(self, budget):
        self.budget, self.services = budget, {f's{i:02d}' for i in range(15)} | {'payment'}

    def call(self, name, arguments, allowed):
        self.budget.reserve_tool()
        long = 'x' * 400
        span = lambda t, s: f'ev:span:{t:032x}/{s:016x}'
        if name == 'find_traces':
            items = [{'trace_id': f'{t:032x}', 'span_count': 48, 'error_span_count': 7,
                      'evidence_ids': [span(t, s) for s in range(5)]} for t in range(50)]
        elif name == 'get_service_dependencies':
            items = [{'caller': f's{i:02d}', 'callee': 'payment' if i == 0 else f's{i + 1:02d}',
                      'evidence': [{'trace_id': f'{t:032x}', 'span_id': f'{t:016x}', 'parent_span_id': 'p'} for t in range(50)]}
                     for i in range(14)]
        elif name == 'get_trace':
            items = [{'evidence_id': span(0, s), 'trace_id': f'{0:032x}', 'span_id': f'{s:016x}', 'service': 'payment',
                      'operation_name': 'charge', 'start_time_us': s, 'duration_us': 100, 'self_time_us': 10,
                      'error_marked': s % 7 == 0, 'child_evidence_ids': [span(0, s + 1)], 'source': 'jaeger_snapshot',
                      'scope': 'W', 'tags': [{'key': f'k{k}', 'type': 'string', 'value': long} for k in range(25)]
                      + [{'key': 'otel.status_description', 'type': 'string', 'value': 'Invalid token'}]}
                     for s in range(50)]
        elif name == 'search_logs':
            items = [{'evidence_id': f'ev:log:i/{n}', 'source': 'normalized_log_snapshot', 'service': 'payment',
                      'scope': 'W', 'severity': 'info', 'body': 'routine ' + long * 2, 'timestamp_us': n,
                      'trace_id': None, 'span_id': None, 'exception_type': None, 'index': 'i', 'doc_id': str(n)}
                     for n in range(49)]
            items.append({**items[0], 'evidence_id': 'ev:log:i/err', 'severity': 'warn',
                          'body': 'Payment request failed. Invalid token. ' + long})
        elif name == 'get_log_templates':
            items = [{'evidence_id': f'ev:tpl:{n}', 'source': 'drain3_template', 'service': 'payment',
                      'template_sha256': 'f' * 64, 'lineage': [f'ev:log:i/{k}' for k in range(60)]} for n in range(30)]
        elif name == 'query_metric':
            items = [{'evidence_id': f'ev:metric:{arguments.get("metric_key")}@{n}', 'source': 'metric_sample',
                      'service': 'payment', 'resource': arguments.get('metric_key'), 'unit': 'cores',
                      'scope': 'W' if n % 2 else 'B', 'timestamp_us': n, 'value': float(n), 'query_key': 'q'}
                     for n in range(120)]
        elif name == 'get_k8s_events':
            items = [{'evidence_id': f'ev:k8s:{n}', 'source': 'kubernetes_event', 'reason': 'BackOff',
                      'message': long, 'service': 'payment', 'scope': 'W', 'uid': 'u'} for n in range(50)]
        elif name == 'get_evidence':
            return {'evidence_id': arguments['evidence_id'], 'source': 'jaeger_snapshot', 'scope': 'W'}
        else:
            return {'items': [], 'total': 0, 'truncated': False, 'gaps': ['none']}
        return {'items': items, 'total': len(items) * 10, 'truncated': True}


class RequestSizeTests(unittest.TestCase):
    """Groq free tier rejects any request over 8K tokens (HTTP 413); each agent request stays small."""

    def big_correlation(self):
        components = {part: {'raw_value': 1.0, 'missing_reason': None,
                             'evidence_ids': [f'ev:span:{n:032x}/{n:016x}' for n in range(50)]}
                      for part in ('E_own', 'L_self', 'G_log', 'K_k8s', 'M_res', 'P_prop')}
        rows = [{'service': f's{i:02d}', 'score': 1 - i / 20, 'partial_score': None, 'components': components}
                for i in range(15)]
        return {'b1': {'services': rows, 'ranking': [{'service': row['service'], 'score': row['score'],
                                                       'rank': i + 1} for i, row in enumerate(rows)]},
                'gaps': [{'reason': 'r'}], 'evidence': {}}

    def run_investigation(self):
        sent, every = {}, []
        self.every = every

        class Calls:
            budget = Budget(limit_s=900)

            def ask(self, role, messages, **kwargs):
                self.budget.reserve_llm({'messages': messages})
                sent.setdefault(role, messages)
                every.append((role, messages))
                replies = {'coordinator': {'hypotheses': [{'service': 'payment', 'mechanism': 'errors'}]},
                           'synthesizer': {'summary': {'text': 's', 'evidence_ids': []}, 'root_cause': None,
                                           'propagation': [], 'alternatives': [], 'gaps': [], 'next_steps': []}}
                return {'content': json.dumps(replies.get(role, {'findings': []}))}
        calls = Calls()
        report = investigate(demo_request(), self.big_correlation(), calls, _BigTools(calls.budget), lambda *a: None)
        return report, sent

    def test_each_agent_request_under_15kb_and_session_under_60kb(self):
        report, sent = self.run_investigation()
        self.assertIsNone(report.get('incomplete_reason'))
        sizes = [(role, len(json.dumps(messages, ensure_ascii=False).encode())) for role, messages in self.every]
        # No hypothesis is supported in this fixture, so the one feedback round runs as well.
        self.assertEqual([role for role, _ in sizes], ['coordinator', 'trace', 'logs_context'] * 2 + ['synthesizer'])
        for role, size in sizes:
            self.assertLess(size, 15_000, role)
        self.assertLess(sum(size for _, size in sizes), 60_000)

    def test_overview_top5_with_two_evidence_ids(self):
        from backend.agents import build_overview
        overview = build_overview(self.big_correlation(), demo_request())
        self.assertEqual([row['service'] for row in overview['services']], ['s00', 's01', 's02', 's03', 's04'])
        self.assertTrue(all(len(part['evidence_ids']) <= 2 for row in overview['services']
                            for part in row['components'].values()))
        self.assertEqual(len(overview['ranking']), 5)

    def test_condensed_views_keep_error_signal_and_citable_ids(self):
        _, sent = self.run_investigation()
        trace = json.loads(sent['trace'][1]['content'])['observations']
        self.assertLessEqual(len(trace['traces']['items']), 5)
        self.assertTrue(all(len(item['evidence_ids']) <= 2 for item in trace['traces']['items']))
        self.assertLessEqual(len(trace['trace']['items']), 15)
        self.assertTrue(trace['trace']['items'][0]['error_marked'])
        self.assertIn('Invalid token', json.dumps(trace['trace']))
        self.assertTrue(all('payment' in (edge['caller'], edge['callee']) for edge in trace['dependencies']['items']))
        logs = json.loads(sent['logs_context'][1]['content'])['observations']
        self.assertEqual(logs['search_logs']['items'][0]['evidence_id'], 'ev:log:i/err')
        self.assertLessEqual(len(logs['search_logs']['items']), 12)
        self.assertTrue(all(len(item['body']) <= 200 for item in logs['search_logs']['items']))
        self.assertTrue(all(set(view['by_scope']) == {'B', 'W'} for view in logs['metrics']))


def _scripted(replies, seen=None, budget=None):
    class Calls:
        def __init__(self):
            self.budget = budget or Budget()

        def ask(self, role, messages, **kwargs):
            self.budget.reserve_llm({'messages': messages})
            if seen is not None:
                seen.append((role, messages))
            return {'role': 'assistant', 'content': json.dumps(replies[role].pop(0))}
    return Calls()


_NO_CONCLUSION = {'summary': {'text': 'none', 'evidence_ids': []}, 'root_cause': None,
                  'propagation': [], 'alternatives': [], 'gaps': [], 'next_steps': []}


class FeedbackLoopTests(unittest.TestCase):
    """One coordinator re-plan when no hypothesis is supported; strongest error evidence is computed by code."""

    def setUp(self):
        self.payload = demo_request()
        self.correlation = analyze_input(self.payload)

    def run_graph(self, trace_findings, budget=None):
        seen, events = [], []
        replies = {'coordinator': [{'hypotheses': [{'service': 'checkout', 'mechanism': 'slow calls'}]},
                                   {'hypotheses': [{'service': 'payment', 'mechanism': 'failed requests'}]}],
                   'trace': [{'findings': trace_findings}, {'findings': []}],
                   'logs_context': [{'findings': []}, {'findings': []}],
                   'synthesizer': [dict(_NO_CONCLUSION)]}
        calls = _scripted(replies, seen, budget)
        tools = SnapshotTools(self.correlation, self.payload, calls.budget, nullcontext, lambda *a: None)
        report = investigate(self.payload, self.correlation, calls, tools, lambda *a: events.append(a))
        return report, seen, [e[1] for e in events if e[0] == 'agent']

    def test_no_supported_hypothesis_replans_once_with_observations_and_strongest_errors(self):
        report, seen, roles = self.run_graph([{'hypothesis_id': 'H1', 'verdict': 'inconclusive', 'text': 't', 'evidence_ids': []}])
        self.assertEqual(roles, ['coordinator', 'trace', 'logs_context', 'coordinator', 'trace', 'logs_context', 'synthesizer'])
        second = json.loads(seen[3][1][1]['content'])
        self.assertEqual(second['previous_round']['hypotheses'][0]['mechanism'], 'slow calls')
        self.assertIn('trace', second['previous_round'])
        self.assertIn('strongest_errors', second)
        self.assertIn('feedback_round_used', report['gaps'])
        self.assertTrue(report['budget']['feedback_round'])
        synth = json.loads(seen[-1][1][1]['content'])
        self.assertIn('strongest_errors', synth)
        self.assertEqual(synth['hypotheses']['hypotheses'][0]['mechanism'], 'failed requests')

    def test_supported_hypothesis_goes_straight_to_synthesis(self):
        report, _, roles = self.run_graph([{'hypothesis_id': 'H1', 'verdict': 'supports', 'text': 't', 'evidence_ids': []}])
        self.assertEqual(roles, ['coordinator', 'trace', 'logs_context', 'synthesizer'])
        self.assertFalse(report['budget']['feedback_round'])

    def test_replan_is_skipped_with_a_warning_when_the_budget_cannot_fit_it(self):
        report, _, roles = self.run_graph([], budget=Budget(llm_calls=6))
        self.assertEqual(roles, ['coordinator', 'trace', 'logs_context', 'synthesizer'])
        self.assertIn('feedback_round_skipped_budget', report['gaps'])

    def test_coordinator_prompt_asks_for_error_and_latency_hypotheses_without_case_names(self):
        _, seen, _ = self.run_graph([{'hypothesis_id': 'H1', 'verdict': 'supports', 'text': 't', 'evidence_ids': []}])
        system = seen[0][1][0]['content'].lower()
        for word in ('error', 'latency', 'resource'):
            self.assertIn(word, system)
        from backend.llm import _LABEL
        self.assertIsNone(_LABEL.search(system))
        for service in ('payment', 'checkout', 'cart', 'ad service', 'product-catalog'):
            self.assertNotIn(service, system)

    def test_strongest_errors_rank_by_increase_in_window_and_cap(self):
        from backend.agents import strongest_errors
        evidence = {}
        def span(n, service, scope, error=True):
            evidence[f'ev:span:{n}'] = {'source': 'jaeger_snapshot', 'service': service, 'scope': scope,
                                        'operation_name': 'op-' + service, 'error_marked': error,
                                        'tags': [{'key': 'otel.status_description', 'value': 'boom ' + service}]}
        def log(n, service, scope, body, severity='warn'):
            evidence[f'ev:log:{n}'] = {'source': 'normalized_log_snapshot', 'service': service, 'scope': scope,
                                       'severity': severity, 'body': body, 'exception_type': None}
        n = 0
        for service, w, b in (('a', 9, 0), ('b', 3, 0), ('c', 4, 4)):
            for _ in range(w):
                n += 1; span(n, service, 'W')
            for _ in range(b):
                n += 1; span(n, service, 'B')
        for _ in range(6):
            n += 1; log(n, 'a', 'W', 'request failed: invalid input')
        n += 1; log(n, 'z', 'W', 'routine message', severity='info')
        view = strongest_errors({'evidence': evidence}, cap=5)
        self.assertEqual([row['service'] for row in view['error_spans']], ['a', 'b'])  # c did not increase
        self.assertEqual(view['error_spans'][0]['W'], 9)
        self.assertEqual(view['error_spans'][0]['status'], 'boom a')
        self.assertTrue(view['error_spans'][0]['evidence_id'].startswith('ev:span:'))
        self.assertEqual([row['service'] for row in view['error_logs']], ['a'])
        self.assertLess(len(json.dumps(view)), 4000)

    def test_strongest_errors_prefer_where_the_error_is_raised_on_ties(self):
        from backend.agents import strongest_errors
        evidence = {}
        for n in range(3):
            child, parent = f'ev:span:c{n}', f'ev:span:p{n}'
            evidence[parent] = {'source': 'jaeger_snapshot', 'service': 'aaa-caller', 'scope': 'W', 'operation_name': 'call',
                                'error_marked': True, 'child_evidence_ids': [child], 'tags': []}
            evidence[child] = {'source': 'jaeger_snapshot', 'service': 'zzz-callee', 'scope': 'W', 'operation_name': 'serve',
                               'error_marked': True, 'child_evidence_ids': [], 'tags': []}
        view = strongest_errors({'evidence': evidence}, cap=1)
        self.assertEqual(view['error_spans'][0]['service'], 'zzz-callee')
        self.assertEqual(view['error_spans'][0]['origin_W'], 3)


class SynthesisRuleTests(unittest.TestCase):
    """PDF 7.1 step 5: a hypothesis supported by >=2 evidence of 2 source types and not refuted is concluded."""

    def setUp(self):
        self.payload = demo_request()
        self.correlation = analyze_input(self.payload)
        ev = self.correlation['evidence']
        self.log = next(k for k, v in ev.items() if v['source'] == 'normalized_log_snapshot' and v.get('scope') == 'W' and v['service'] == 'payment')
        # Second source type: payment's W error span (payment's W metrics are not above baseline, so they no longer count).
        self.metric = next(k for k, v in ev.items() if v['source'] == 'jaeger_snapshot' and v.get('scope') == 'W'
                           and v['service'] == 'payment' and v.get('error_marked'))
        self.log2 = [k for k, v in ev.items() if v['source'] == 'normalized_log_snapshot' and v.get('scope') == 'W' and v['service'] == 'payment'][1]

    def run_graph(self, coordinator, trace, logs, synth, repair=None):
        seen = []
        replies = {'coordinator': [coordinator], 'trace': [{'findings': trace}], 'logs_context': [{'findings': logs}],
                   'synthesizer': [synth], 'synthesizer_repair': [repair or synth]}
        calls = _scripted(replies, seen)
        tools = SnapshotTools(self.correlation, self.payload, calls.budget, nullcontext, lambda *a: None)
        return investigate(self.payload, self.correlation, calls, tools, lambda *a: None), seen

    def hypothesis(self):
        return {'hypotheses': [{'service': 'payment', 'mechanism': 'requests fail'}]}

    def test_confirmed_hypothesis_is_concluded_when_synthesizer_leaves_root_null(self):
        support = {'hypothesis_id': 'H1', 'verdict': 'supports', 'text': 'errors and metric', 'evidence_ids': [self.log, self.metric]}
        report, seen = self.run_graph(self.hypothesis(), [], [support], dict(_NO_CONCLUSION))
        roles = [role for role, _ in seen]
        self.assertEqual(roles[-2:], ['synthesizer', 'synthesizer_repair'])
        repair = json.loads(seen[-1][1][1]['content'])
        self.assertIn('root_cause_missing_for_confirmed_hypothesis', json.dumps(repair['problems']))
        synth = json.loads(seen[-2][1][1]['content'])
        self.assertEqual(synth['confirmed_hypotheses'][0]['service'], 'payment')
        self.assertEqual(report['root_cause']['service'], 'payment')
        self.assertEqual(set(report['root_cause']['evidence_ids']), {self.log, self.metric})
        self.assertIn('root_cause_from_confirmed_hypothesis', report['gaps'])

    def test_refuted_or_single_source_hypothesis_is_not_forced(self):
        cases = ([{'hypothesis_id': 'H1', 'verdict': 'refutes', 'text': 'no', 'evidence_ids': [self.metric]}],
                 [])
        for trace in cases:
            support = {'hypothesis_id': 'H1', 'verdict': 'supports', 'text': 'logs only',
                       'evidence_ids': [self.log] + ([self.metric] if trace else [self.log2])}
            with self.subTest(refuted=bool(trace)):
                report, seen = self.run_graph(self.hypothesis(), trace, [support], dict(_NO_CONCLUSION))
                self.assertIsNone(report['root_cause'])
                self.assertNotIn('synthesizer_repair', [role for role, _ in seen])

    def test_coordinator_without_hypotheses_falls_back_to_b1_top_services(self):
        support = {'hypothesis_id': 'H1', 'verdict': 'supports', 'text': 't', 'evidence_ids': []}
        report, seen = self.run_graph({'findings': [{'text': 'wrong key'}]}, [support], [], dict(_NO_CONCLUSION))
        trace_input = json.loads(seen[1][1][1]['content'])
        self.assertEqual([h['service'] for h in trace_input['hypotheses']['hypotheses']], ['payment', 'checkout'])
        self.assertIn('coordinator_hypotheses_missing_b1_used', report['gaps'])
        self.assertNotIn('findings', seen[0][1][0]['content'])

    def test_coordinator_list_under_another_key_is_still_read(self):
        support = {'hypothesis_id': 'H1', 'verdict': 'supports', 'text': 't', 'evidence_ids': []}
        report, seen = self.run_graph({'items': [{'service': 'checkout', 'summary': 'requests rejected'}]}, [support], [],
                                      dict(_NO_CONCLUSION))
        hypotheses = json.loads(seen[1][1][1]['content'])['hypotheses']['hypotheses']
        self.assertEqual((hypotheses[0]['service'], hypotheses[0]['mechanism']), ('checkout', 'requests rejected'))
        self.assertNotIn('coordinator_hypotheses_missing_b1_used', report['gaps'])

    def test_session_caps_fit_two_rounds(self):
        Budget(tool_calls=29).reserve_tool()
        with self.assertRaises(BudgetExceeded):
            Budget(tool_calls=30).reserve_tool()
        Budget(input_bytes=89_000).reserve_llm({'p': 'x'})
        with self.assertRaises(BudgetExceeded):
            Budget(input_bytes=90_000).reserve_llm({'p': 'x'})
        with self.assertRaises(BudgetExceeded):
            Budget(llm_calls=12).reserve_llm({'p': 'x'})
