// native/build.ps1 sets this: static files for the desktop app instead of a Next.js server.
const desktopApi = process.env.NEXT_PUBLIC_API_BASE;

/** @type {import('next').NextConfig} */
const nextConfig = {
  ...(desktopApi ? { output: 'export' } : {}),
  trailingSlash: true,
  images: { unoptimized: true },
  rewrites: async () => [
    { source: '/api/:path*', destination: 'http://127.0.0.1:10934/api/:path*' },
    { source: '/image/:path*', destination: 'http://127.0.0.1:10934/image/:path*' },
    { source: '/ws', destination: 'http://127.0.0.1:10934/ws' },
    { source: '/health', destination: 'http://127.0.0.1:10934/health' },
  ],
};

module.exports = nextConfig;
