import { handleTikTok } from '../../../lib/tiktok-api';
export const dynamic = 'force-dynamic';
export async function POST(request: Request) { return handleTikTok(request); }
