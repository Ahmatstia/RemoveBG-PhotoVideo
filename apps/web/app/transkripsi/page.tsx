export const metadata = {"title": "Transkripsi — MyTools", "description": "Ubah suara YouTube atau file audio/video menjadi teks dan subtitle."};
import Engine from "@/features/media-workspace/media-workspace-page";
export default function Page() { return <Engine initialTool="transcription"/>; }
