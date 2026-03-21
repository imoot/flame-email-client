import { NextResponse } from 'next/server';

export async function POST() {
  const botStartUrl = process.env.BOT_START_URL || 'http://localhost:7860/start';

  try {
    const response = await fetch(botStartUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ createDailyRoom: true }),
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
