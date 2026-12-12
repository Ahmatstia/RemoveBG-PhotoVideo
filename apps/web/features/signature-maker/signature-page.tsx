"use client";
import { StudioShell } from "@/components/studio-shell";
import { SignaturePad } from "./signature-pad";
export default function SignaturePage() {
  return <StudioShell activeTool="pdf-editor" activeFeature="signature" category="Dokumen" title="Buat tanda tangan" description="Gambar tanda tangan, lalu simpan sebagai PNG transparan. Tidak memerlukan file PDF atau backend Python.">
    <SignaturePad/>
    <p className="field-hint">Untuk memasangnya ke dokumen, unduh PNG lalu pilih PNG tersebut pada halaman Isi & tanda tangan PDF.</p>
    <a className="secondary-button" href="/pdf-studio/editor/">Isi & tanda tangan PDF</a>
  </StudioShell>;
}
