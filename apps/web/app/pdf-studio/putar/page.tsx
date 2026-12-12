export const metadata = {"title": "Putar halaman — MyTools", "description": "Putar semua atau sebagian halaman."};
import Engine from "@/features/pdf-studio/pdf-studio-page";
export default function Page() { return <Engine initialOperation="rotate"/>; }
