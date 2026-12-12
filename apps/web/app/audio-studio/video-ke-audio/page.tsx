export const metadata = {"title": "Video ke audio — MyTools", "description": "Simpan suara dari video sebagai file audio."};
import Engine from "@/features/audio-studio/audio-studio-page";
export default function Page() { return <Engine initialOperation="extract"/>; }
