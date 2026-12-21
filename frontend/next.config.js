/** @type {import('next').NextConfig} */
const isStaticExport = process.env.NEXT_OUTPUT_EXPORT === 'true';

const nextConfig = {
  reactStrictMode: true,
  env: { NEXT_PUBLIC_TERMINAL_VERSION: require('./package.json').version },
  ...(isStaticExport
    ? {
        output: 'export',
        trailingSlash: true,
        images: { unoptimized: true },
      }
    : {
        async rewrites() {
          return [
            {
              source: '/api/:path*',
              destination: process.env.BACKEND_URL
                ? `${process.env.BACKEND_URL}/api/:path*`
                : 'http://127.0.0.1:8000/api/:path*',
            },
          ];
        },
      }),
};

module.exports = nextConfig;
