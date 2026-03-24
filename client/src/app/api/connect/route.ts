import { NextResponse } from 'next/server';
import { cookies } from 'next/headers';

export async function POST() {
  const botStartUrl = process.env.BOT_START_URL || 'http://localhost:8000/start';

  const cookieStore = await cookies();
  const grantId = cookieStore.get('nylas_grant_id')?.value;

  if (!grantId) {
    return NextResponse.json({ error: 'not_authenticated' }, { status: 401 });
  }

  try {
    const response = await fetch(botStartUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ grant_id: grantId }),
    });

    if (!response.ok) {
      throw new Error(`Failed to connect: ${response.statusText}`);
    }

    const data = await response.json();
    if (data.error) throw new Error(data.error);

    return NextResponse.json(data);
  } catch (error) {
    return NextResponse.json(
      { error: `Failed to process connection request: ${error}` },
      { status: 500 }
    );
  }
}
