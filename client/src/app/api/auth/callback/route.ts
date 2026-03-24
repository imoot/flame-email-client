import { NextRequest, NextResponse } from 'next/server';

export async function GET(request: NextRequest) {
  const { searchParams } = new URL(request.url);
  const code = searchParams.get('code');

  if (!code) {
    return new NextResponse(
      `<html><body><script>
        window.opener && window.opener.postMessage({type:'nylas_auth_error',error:'No code provided'},'*');
        window.close();
      </script></body></html>`,
      { status: 400, headers: { 'Content-Type': 'text/html' } }
    );
  }

  const botStartUrl = process.env.BOT_START_URL || 'http://localhost:8000/start';
  const apiUrl = new URL(botStartUrl).origin;

  try {
    const response = await fetch(`${apiUrl}/auth/exchange?code=${encodeURIComponent(code)}`);
    if (!response.ok) {
      throw new Error(`Exchange failed: ${response.statusText}`);
    }
    const data = await response.json();
    const grantId = data.grant_id;

    const html = `<html><body><script>
      window.opener && window.opener.postMessage({type:'nylas_auth_complete'},'*');
      window.close();
    </script></body></html>`;

    const res = new NextResponse(html, {
      status: 200,
      headers: { 'Content-Type': 'text/html' },
    });
    res.cookies.set('nylas_grant_id', grantId, {
      httpOnly: true,
      sameSite: 'lax',
      path: '/',
      maxAge: 60 * 60 * 24 * 30, // 30 days
    });
    return res;
  } catch (error) {
    const html = `<html><body><script>
      window.opener && window.opener.postMessage({type:'nylas_auth_error',error:${JSON.stringify(String(error))}},'*');
      window.close();
    </script></body></html>`;
    return new NextResponse(html, {
      status: 500,
      headers: { 'Content-Type': 'text/html' },
    });
  }
}
