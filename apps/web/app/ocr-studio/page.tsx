import type { Metadata } from "next";
import OcrStudioPage from "@/features/ocr-studio/ocr-studio-page";

export const metadata: Metadata = { title: "OCR Studio — MyTools", description: "Ambil, periksa, dan koreksi teks dari gambar dan PDF scan secara lokal." };
export default function Page() { return <OcrStudioPage />; }
