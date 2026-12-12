import type { Metadata } from "next";
import PrivacyRedactorPage from "@/features/privacy-redactor/privacy-redactor-page";
export const metadata: Metadata = { title: "Sensor Data Pribadi — MyTools", description: "Tutup data sensitif pada foto dan screenshot secara lokal, lalu unduh PNG yang telah diratakan." };
export default function Page() { return <PrivacyRedactorPage/>; }
