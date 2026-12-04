import { VoiceConsole } from '@/components/console/voice-console';
import { getTokenConfig } from '@/lib/token';

export default function AppConsolePage() {
  const { tokenServerId, tokenEndpoint, agentName } = getTokenConfig();
  return (
    <VoiceConsole
      tokenServerId={tokenServerId}
      tokenEndpoint={tokenEndpoint}
      agentName={agentName}
    />
  );
}
