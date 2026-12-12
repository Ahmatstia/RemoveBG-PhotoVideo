export const metadata = {"title": "Hapus halaman — MyTools", "description": "Buang halaman yang tidak diperlukan."};
import Engine from "@/features/pdf-studio/pdf-studio-page";
export default function Page() { return <Engine initialOperation="delete"/>; }
