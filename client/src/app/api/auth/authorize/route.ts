import { NextResponse } from 'next/server';

export async function GET() {
  const botStartUrl = process.env.BOT_START_URL || 'http://localhost:8000/start';
  const apiUrl = new URL(botStartUrl).origin;

  try {
    const response = await fetch(`${apiUrl}/auth/url`);
    if (!response.ok) {
      let detail = response.statusText;
      try { detail = (await response.json()).detail ?? detail; } catch {}
      throw new Error(`Failed to get auth URL: ${detail}`);
    }
    const data = await response.json();
    return NextResponse.redirect(data.auth_url);
  } catch (error) {
    return NextResponse.json(
      { error: `Failed to initiate authentication: ${error}` },
      { status: 500 }
    );
  }
}
