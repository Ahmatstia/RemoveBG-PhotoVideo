export const metadata = {"title": "Gabung PDF — MyTools", "description": "Satukan beberapa PDF sesuai urutan file."};
import Engine from "@/features/pdf-studio/pdf-studio-page";
export default function Page() { return <Engine initialOperation="merge"/>; }
