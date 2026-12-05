import type { NextConfig } from 'next';
import path from 'node:path';

const nextConfig: NextConfig = {
  // Self-contained server bundle (.next/standalone) so the host only needs Node.
  output: 'standalone',
  outputFileTracingRoot: path.join(__dirname),
};

export default nextConfig;
