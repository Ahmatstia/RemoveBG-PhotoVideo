import type { Metadata } from "next";
import PdfStudioPage from "@/features/pdf-studio/pdf-studio-page";

export const metadata: Metadata = { title: "PDF Studio — MyTools", description: "Gabung, pisah, atur halaman, kompres, dan konversi PDF secara lokal." };
export default function Page() { return <PdfStudioPage />; }
