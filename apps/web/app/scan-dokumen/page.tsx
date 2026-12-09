import type { Metadata } from "next";
import DocumentScannerPage from "@/features/document-scanner/document-scanner-page";

export const metadata: Metadata = { title: "Scan Dokumen — MyTools", description: "Luruskan foto dokumen, perjelas tulisan dan susun menjadi PDF secara lokal." };
export default function Page() { return <DocumentScannerPage />; }
