import type { Metadata } from "next";
import PresentationStudioPage from "@/features/presentation-studio/presentation-studio-page";

export const metadata:Metadata={title:"Studio Presentasi — MyTools",description:"Rekam layar, webcam dan mikrofon secara lokal, dengan jeda dan cadangan browser."};
export default function Page(){return <PresentationStudioPage/>;}
