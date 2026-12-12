export const metadata = {"title": "Pisah PDF — MyTools", "description": "Satu file per halaman atau per rentang, dalam ZIP."};
import Engine from "@/features/pdf-studio/pdf-studio-page";
export default function Page() { return <Engine initialOperation="split"/>; }
