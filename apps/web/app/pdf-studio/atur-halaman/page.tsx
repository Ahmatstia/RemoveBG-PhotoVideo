export const metadata = {"title": "Atur urutan — MyTools", "description": "Susun ulang seluruh halaman PDF."};
import Engine from "@/features/pdf-studio/pdf-studio-page";
export default function Page() { return <Engine initialOperation="organize"/>; }
