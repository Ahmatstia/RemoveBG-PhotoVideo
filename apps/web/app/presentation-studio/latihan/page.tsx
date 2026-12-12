export const metadata = {"title": "Latihan presentasi — MyTools", "description": "Baca naskah berjalan dan latih durasi, dengan atau tanpa rekaman."};
import Engine from "@/features/presentation-studio/presentation-studio-page";
export default function Page() { return <Engine practiceMode={true}/>; }
