export const metadata = {"title": "PDF ke gambar — MyTools", "description": "Ekspor halaman ke PNG/JPG dalam ZIP."};
import Engine from "@/features/pdf-studio/pdf-studio-page";
export default function Page() { return <Engine initialOperation="pdf-to-images"/>; }
