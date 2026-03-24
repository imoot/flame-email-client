import { NextResponse } from 'next/server';
import { cookies } from 'next/headers';

export async function GET() {
  const cookieStore = await cookies();
  const grantId = cookieStore.get('nylas_grant_id')?.value;
  return NextResponse.json({ authenticated: !!grantId });
}
