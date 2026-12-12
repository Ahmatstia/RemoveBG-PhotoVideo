export const metadata = {"title": "Ambil halaman — MyTools", "description": "Simpan halaman pilihan sebagai satu PDF."};
import Engine from "@/features/pdf-studio/pdf-studio-page";
export default function Page() { return <Engine initialOperation="extract"/>; }
