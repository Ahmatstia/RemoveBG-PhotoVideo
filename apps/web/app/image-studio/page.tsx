import type { Metadata } from "next";
import ImageStudioPage from "@/features/image-studio/image-studio-page";

export const metadata: Metadata = { title: "Image Studio — MyTools", description: "Ubah ukuran, format, dan kualitas gambar di browser." };

export default function Page() { return <ImageStudioPage />; }
