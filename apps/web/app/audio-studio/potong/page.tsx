export const metadata = {"title": "Potong audio — MyTools", "description": "Tentukan bagian yang ingin kamu simpan."};
import Engine from "@/features/audio-studio/audio-studio-page";
export default function Page() { return <Engine initialOperation="trim"/>; }
