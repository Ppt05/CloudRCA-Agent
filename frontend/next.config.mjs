// API_ORIGIN lets a container or cluster point the proxy at the API Service; local demo keeps loopback.
const apiOrigin = process.env.API_ORIGIN || 'http://127.0.0.1:8000';

const config = {
  async rewrites() {
    return [{ source: '/api/:path*', destination: `${apiOrigin}/api/:path*` }];
  },
};
export default config;
