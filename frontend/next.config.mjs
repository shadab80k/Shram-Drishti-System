/** @type {import('next').NextConfig} */
const nextConfig = {
  // enable the standalone output used by infra/docker/Dockerfile.frontend
  output: "standalone",
};

export default nextConfig;
