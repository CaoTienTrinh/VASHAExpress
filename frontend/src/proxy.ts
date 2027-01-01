import { NextResponse, userAgent, type NextRequest } from "next/server";

// Keep phone requests out of the page renderer, including landscape mode.
export function proxy(request: NextRequest) {
  if (
    request.headers.get("sec-ch-ua-mobile") === "?1" ||
    userAgent(request).device.type === "mobile"
  ) {
    return new Response("Vui lòng mở VASHA Express trên máy tính.", {
      status: 403,
      headers: {
        "Content-Type": "text/plain; charset=utf-8",
        "Cache-Control": "private, no-store",
      },
    });
  }
  return NextResponse.next();
}

export const config = {
  matcher: [
    "/((?!api/|_next/|assets/|vendor/|vasha-home/assets/|favicon.ico).*)",
  ],
};
