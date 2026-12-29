import { NextResponse, type NextRequest } from "next/server";

// Cheap routing guard only (cookie present?). The API validates the session on every call.
export function middleware(request: NextRequest) {
  const hasSession = request.cookies.has("udyog_session");
  const { pathname } = request.nextUrl;
  if (pathname.startsWith("/dashboard") && !hasSession) {
    return NextResponse.redirect(new URL("/login", request.url));
  }
  if (pathname === "/login" && hasSession) {
    return NextResponse.redirect(new URL("/dashboard", request.url));
  }
  return NextResponse.next();
}

export const config = { matcher: ["/dashboard/:path*", "/login"] };
