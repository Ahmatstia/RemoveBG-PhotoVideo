import type { Metadata } from "next";
import SubtitlesPage from "@/features/subtitles/subtitles-page";

export const metadata: Metadata = { title: "Subtitle otomatis — MyTools", description: "Buat subtitle dari ucapan video, periksa teks dan waktunya, lalu unduh SRT atau MP4 bersubtitle." };
export default function Page() { return <SubtitlesPage/>; }
