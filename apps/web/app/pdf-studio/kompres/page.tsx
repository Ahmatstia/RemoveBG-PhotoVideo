export const metadata = {"title": "Kompres PDF — MyTools", "description": "Optimasi struktur dan pilihan kualitas gambar."};
import Engine from "@/features/pdf-studio/pdf-studio-page";
export default function Page() { return <Engine initialOperation="compress"/>; }
