export const metadata = {"title": "Gambar ke PDF — MyTools", "description": "Satukan JPG, PNG, dan WebP menjadi PDF."};
import Engine from "@/features/pdf-studio/pdf-studio-page";
export default function Page() { return <Engine initialOperation="images-to-pdf"/>; }
