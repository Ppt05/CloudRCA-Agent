{{- define "cloudrca.name" -}}{{ .Release.Name | trunc 40 | trimSuffix "-" }}{{- end -}}

{{- define "cloudrca.labels" -}}
app.kubernetes.io/part-of: cloudrca
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version }}
{{- end -}}

{{- define "cloudrca.selector" -}}
app.kubernetes.io/instance: {{ .root.Release.Name }}
app.kubernetes.io/component: {{ .component }}
{{- end -}}

{{- define "cloudrca.image" -}}
{{- $registry := .root.Values.images.registry -}}
{{- if $registry -}}{{ $registry | trimSuffix "/" }}/{{ .name }}:{{ .root.Values.images.tag }}{{- else -}}{{ .name }}:{{ .root.Values.images.tag }}{{- end -}}
{{- end -}}

{{- define "cloudrca.postgresHost" -}}{{ include "cloudrca.name" . }}-postgres{{- end -}}

{{/* Generated once, then read back from the live Secret so upgrades keep the value. */}}
{{- define "cloudrca.persistentRandom" -}}
{{- $existing := lookup "v1" "Secret" .root.Release.Namespace .secret -}}
{{- if and $existing (index $existing.data .key) -}}
{{- index $existing.data .key -}}
{{- else -}}
{{- randAlphaNum 32 | b64enc -}}
{{- end -}}
{{- end -}}

{{- define "cloudrca.podSecurity" -}}
securityContext:
  runAsNonRoot: true
  seccompProfile: {type: RuntimeDefault}
{{- end -}}

{{- define "cloudrca.containerSecurity" -}}
securityContext:
  allowPrivilegeEscalation: false
  readOnlyRootFilesystem: true
  capabilities: {drop: [ALL]}
{{- end -}}

{{/* DATABASE_URL for the api/worker containers; the password stays in the Secret. */}}
{{- define "cloudrca.databaseEnv" -}}
- name: POSTGRES_PASSWORD
  valueFrom:
    secretKeyRef: {name: {{ include "cloudrca.name" . }}-postgres, key: password}
- name: DATABASE_URL
  value: postgresql+psycopg://{{ .Values.postgres.user }}:$(POSTGRES_PASSWORD)@{{ include "cloudrca.postgresHost" . }}:5432/{{ .Values.postgres.database }}
- name: CLOUDRCA_DATABASE_HOSTS
  value: {{ include "cloudrca.postgresHost" . }}
- name: CLOUDRCA_LLM_PROFILE
  value: {{ .Values.llm.profile | quote }}
- name: CLOUDRCA_CAPTURE_CONFIG
  value: /etc/cloudrca/capture/capture.json
- name: KUBECONFIG
  value: /etc/cloudrca/kube/config
- name: HOME
  value: /tmp
{{- end -}}

{{- define "cloudrca.configVolumes" -}}
- name: capture
  configMap: {name: {{ include "cloudrca.name" . }}-capture, items: [{key: capture.json, path: capture.json}]}
- name: kubeconfig
  configMap: {name: {{ include "cloudrca.name" . }}-capture, items: [{key: kubeconfig, path: config}]}
- name: tmp
  emptyDir: {sizeLimit: 64Mi}
{{- end -}}

{{- define "cloudrca.configMounts" -}}
- {name: capture, mountPath: /etc/cloudrca/capture, readOnly: true}
- {name: kubeconfig, mountPath: /etc/cloudrca/kube, readOnly: true}
- {name: tmp, mountPath: /tmp}
{{- end -}}
