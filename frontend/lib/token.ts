export function getTokenConfig() {
  return {
    tokenServerId: process.env.LIVEKIT_TOKEN_SERVER_ID,
    tokenEndpoint: process.env.LIVEKIT_TOKEN_ENDPOINT || '/api/token',
    agentName: process.env.AGENT_NAME || 'scheduler',
  };
}
