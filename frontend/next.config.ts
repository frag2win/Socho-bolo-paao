import path from 'node:path';
import type { NextConfig } from 'next';

const nextConfig: NextConfig = {
  // Self-contained server bundle (.next/standalone) so the host only needs Node.
  output: 'standalone',
  outputFileTracingRoot: path.join(__dirname),
};

export default nextConfig;
