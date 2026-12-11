import { NextRequest, NextResponse } from "next/server";

const SUPPORTED_LANGUAGES = [
  "Auto",
  "Indonesia",
  "English",
  "Japanese",
  "Korean",
  "Mandarin",
  "Spanish",
  "French",
  "German",
  "Arabic",
];

const BACKEND_REQUIRED_MESSAGE =
  "Fitur ini memerlukan backend Python lokal (PyTorch/FFmpeg) yang tidak berjalan di pratinjau web ini. Fitur berbasis browser seperti Image Studio, Buat tanda tangan, dan Studio Presentasi tetap dapat digunakan langsung.";

function resolveApiPath(params: { path?: string[] }) {
  return "/" + (params.path ?? []).join("/");
}

export async function GET(
  _req: NextRequest,
  context: { params: Promise<{ path?: string[] }> }
) {
  const apiPath = resolveApiPath(await context.params);

  if (apiPath === "/health") {
    return NextResponse.json({
      ok: true,
      gpu: null,
      mode: "web-preview",
    });
  }

  if (apiPath === "/languages") {
    return NextResponse.json({ languages: SUPPORTED_LANGUAGES });
  }

  if (apiPath === "/session-token") {
    return NextResponse.json(
      { token: "local-web-session" },
      { headers: { "Cache-Control": "no-store" } }
    );
  }

  if (apiPath === "/jobs") {
    return NextResponse.json({ jobs: [] });
  }

  if (apiPath === "/v1/decision-support/categories") {
    return NextResponse.json({ categories: [] });
  }

  if (apiPath === "/v1/decision-support/products") {
    return NextResponse.json({ products: [], total: 0, has_more: false });
  }

  if (apiPath === "/v1/decision-support/model") {
    return NextResponse.json({
      ready: false,
      evaluation: null,
      message: "Model ML Python lokal tidak aktif di lingkungan pratinjau web.",
    });
  }

  if (apiPath === "/v1/decision-support/annotations") {
    return NextResponse.json({
      category: "",
      aspects: {},
      labels: ["positive", "neutral", "negative"],
      total: 0,
      reviewed: 0,
      reviews: [],
    });
  }

  return NextResponse.json({ detail: BACKEND_REQUIRED_MESSAGE }, { status: 501 });
}

export async function POST(
  _req: NextRequest,
  context: { params: Promise<{ path?: string[] }> }
) {
  await context.params;
  return NextResponse.json({ detail: BACKEND_REQUIRED_MESSAGE }, { status: 501 });
}

export async function PUT(
  _req: NextRequest,
  context: { params: Promise<{ path?: string[] }> }
) {
  await context.params;
  return NextResponse.json({ detail: BACKEND_REQUIRED_MESSAGE }, { status: 501 });
}

export async function DELETE(
  _req: NextRequest,
  context: { params: Promise<{ path?: string[] }> }
) {
  const apiPath = resolveApiPath(await context.params);
  if (apiPath.startsWith("/uploads/") || apiPath === "/shopee/session") {
    return NextResponse.json({ ok: true });
  }
  return NextResponse.json({ detail: BACKEND_REQUIRED_MESSAGE }, { status: 501 });
}
