"use client";

import { ArrowDown, ArrowUp, Download, FileText, RotateCw, ScanLine, Trash2, Upload } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent, PointerEvent } from "react";
import { API, apiFetch } from "@/local-api";
import { StudioShell } from "@/components/studio-shell";
import { openRedactionImage } from "../privacy-redactor/image-handoff";
import "./document-scanner.css";

type Point = [number, number];
type Setting = { points: Point[]; mode: "color" | "gray" | "bw"; rotation: number };
type Uploaded = { id: string; filename: string; preview_url: string; details: { width: number; height: number; size: number } };
type Page = Uploaded & Setting & { file: File };
type Draft = { file: File; setting: Setting }[];
type Job = { id: string; kind: string; state: string; progress: number; message: string; error?: string; result?: { pages: number; output_bytes: number; note: string; files: Record<string, { filename: string }> } };
const CORNERS = ["Kiri atas", "Kanan atas", "Kanan bawah", "Kiri bawah"];
const fullPoints = (): Point[] => [[0,0],[1,0],[1,1],[0,1]];
const settingOf = (page: Setting): Setting => ({ points: page.points.map(([x,y])=>[x,y]), mode: page.mode, rotation: page.rotation });
class ApiError extends Error { constructor(message: string, public status: number) { super(message); } }
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await apiFetch(API+path,init);
  const data = await response.json().catch(()=>({}));
  if (!response.ok) throw new ApiError(typeof data.detail === "string" ? data.detail : "Permintaan gagal. Coba kembali.",response.status);
  return data;
}
function geometryError(page: Page) {
  const points=page.points;
  for(let i=0;i<4;i++) {
    const a=points[i],b=points[(i+1)%4],c=points[(i+2)%4];
    if ((b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0]) < .0001) return "Sudut bersilangan atau terlalu berdekatan. Geser kembali sudut dokumen.";
    if (Math.hypot((a[0]-b[0])*(page.details.width-1),(a[1]-b[1])*(page.details.height-1)) < 32) return "Setiap sisi dokumen minimal 32 piksel. Perluas area pilihan.";
  }
  const area=points.reduce((sum,p,i)=>sum+p[0]*points[(i+1)%4][1]-points[(i+1)%4][0]*p[1],0)/2;
  return area < .01 ? "Area dokumen minimal 1% foto. Perluas area pilihan." : "";
}

export default function DocumentScannerPage() {
  const [ready,setReady]=useState(false);
  const [pages,setPages]=useState<Page[]>([]);
  const [selected,setSelected]=useState("");
  const [phase,setPhase]=useState("");
  const [error,setError]=useState("");
  const [preview,setPreview]=useState<{ key:string; url:string; blob:Blob }|null>(null);
  const [previewError,setPreviewError]=useState("");
  const [retry,setRetry]=useState(0);
  const [dragging,setDragging]=useState(false);
  const [job,setJob]=useState<Job|null>(null);
  const [backup,setBackup]=useState<Draft|null>(null);
  const staged=useRef<Page[]>([]);
  const version=useRef(0);
  const gesture=useRef<{ pointer:number; corner:number }|null>(null);
  const paper=useRef<HTMLDivElement>(null);
  const active=!!job && ["queued","running"].includes(job.state);
  const busy=!ready || active || !!phase;
  const page=pages.find(item=>item.id===selected) ?? pages[0];
  const validation=page ? geometryError(page) : "";
  const previewKey=page ? JSON.stringify([page.id,settingOf(page)]) : "";
  const validAll=pages.length>0 && pages.every(item=>!geometryError(item));
  const dirty=pages.length>0 || !!backup;
  function discard(items: Uploaded[]) { items.forEach(item=>{void request("/api/uploads/"+item.id,{method:"DELETE"}).catch(()=>{});}); }
  function setDraft(next: Page[]) { staged.current=next; setPages(next); }
  useEffect(()=>setReady(true),[]);
  useEffect(()=>()=>{version.current++;discard(staged.current);},[]);
  useEffect(()=>{
    if(!dirty) return;
    const warn=(event:BeforeUnloadEvent)=>{event.preventDefault();event.returnValue="";};
    window.addEventListener("beforeunload",warn); return ()=>window.removeEventListener("beforeunload",warn);
  },[dirty]);
  useEffect(()=>{
    const id=new URLSearchParams(window.location.search).get("job"); if(!id) return;
    const current=version.current, controller=new AbortController();
    request<Job>("/api/jobs/"+encodeURIComponent(id),{signal:controller.signal}).then(value=>{
      if(current!==version.current) return;
      if(value.kind!=="document-scan") throw new Error("Pekerjaan ini bukan hasil Scan Dokumen.");
      setJob(value);
    }).catch(reason=>{if(!controller.signal.aborted && current===version.current)setError(reason.message);});
    return ()=>controller.abort();
  },[]);
  useEffect(()=>{
    if(!job || !active)return;
    let mounted=true, timer:ReturnType<typeof setTimeout>;
    const poll=async()=>{
      try {
        const next=await request<Job>("/api/jobs/"+job.id,{cache:"no-store"});
        if(!mounted)return; setJob(next);setError("");
        if(["queued","running"].includes(next.state))timer=setTimeout(poll,900);
      } catch(reason) {
        if(!mounted)return;
        if(reason instanceof ApiError && reason.status===404) {setJob({...job,state:"failed",error:"Pekerjaan tidak tersedia. Buka kembali draf atau pilih ulang foto."});return;}
        setError(reason instanceof Error?reason.message:"Status belum tersedia. Mencoba kembali…");timer=setTimeout(poll,2500);
      }
    }; void poll(); return ()=>{mounted=false;clearTimeout(timer);};
  },[job?.id,active]);
  useEffect(()=>{
    setPreview(null);
    setPreviewError("");
    if(!page || validation || dragging)return;
    const controller=new AbortController();let url="";
    const timer=setTimeout(async()=>{
      try {
        const response=await apiFetch(API+"/api/uploads/"+page.id+"/scan-preview",{method:"POST",signal:controller.signal,headers:{"Content-Type":"application/json"},body:JSON.stringify(settingOf(page))});
        if(!response.ok){const data=await response.json().catch(()=>({}));throw new Error(data.detail||"Pratinjau belum dapat dibuat.");}
        const blob=await response.blob(); if(controller.signal.aborted)return;
        url=URL.createObjectURL(blob);setPreview({key:previewKey,url,blob});
      }catch(reason){if(!controller.signal.aborted)setPreviewError(reason instanceof Error?reason.message:"Pratinjau gagal. Coba kembali.");}
    },400);
    return ()=>{clearTimeout(timer);controller.abort();if(url)URL.revokeObjectURL(url);};
  },[previewKey,validation,dragging,retry]);

  async function uploadFiles(chosen: File[]) {
    if(!chosen.length || busy)return;
    if(backup && !pages.length){setError("Draf scan sebelumnya masih tersedia. Buka kembali draf, atau pilih Buang draf sebelum memulai foto baru.");return;}
    if(pages.length+chosen.length>10 || chosen.some(file=>!file.size||file.size>25*1048576) || chosen.reduce((sum,file)=>sum+file.size,pages.reduce((sum,item)=>sum+item.details.size,0))>100*1048576){setError("Maksimal 10 foto, 25 MB per file dan 100 MB total. File tidak boleh kosong.");return;}
    const current=++version.current;const added:Page[]=[];
    setError("");setPhase("Memeriksa foto…");
    try {
      for(const file of chosen){
        const form=new FormData();form.append("kind","document-scan");form.append("file",file);
        const value=await request<Uploaded>("/api/uploads",{method:"POST",body:form});
        const item:Page={...value,file,points:fullPoints(),mode:"color",rotation:0};
        if(current!==version.current){discard([...added,item]);return;}added.push(item);
      }
      setDraft([...staged.current,...added]);setSelected(added[0].id);setJob(null);setBackup(null);
      window.history.replaceState(null,"","/scan-dokumen/");
    }catch(reason){discard(added);if(current===version.current)setError(reason instanceof Error?reason.message:"Foto gagal dibaca.");}
    finally{if(current===version.current)setPhase("");}
  }
  function update(changes:Partial<Setting>){if(!page||busy)return;setDraft(staged.current.map(item=>item.id===page.id?{...item,...changes}:item));setError("");}
  function corner(index:number,x:number,y:number){if(!page)return;const points=page.points.map(p=>[...p] as Point);points[index]=[Math.max(0,Math.min(1,x)),Math.max(0,Math.min(1,y))];update({points});}
  function pointer(event:PointerEvent<HTMLButtonElement>,index:number){
    if(busy || !paper.current)return;event.preventDefault();event.currentTarget.focus();event.currentTarget.setPointerCapture(event.pointerId);gesture.current={pointer:event.pointerId,corner:index};setDragging(true);
  }
  function movePointer(event:PointerEvent<HTMLButtonElement>){
    if(!gesture.current||gesture.current.pointer!==event.pointerId||!paper.current)return;
    const rect=paper.current.getBoundingClientRect();
    if(rect.width<=0 || rect.height<=0)return;
    corner(gesture.current.corner,(event.clientX-rect.left)/rect.width,(event.clientY-rect.top)/rect.height);
  }
  function endPointer(){gesture.current=null;setDragging(false);}
  function keys(event:KeyboardEvent<HTMLButtonElement>,index:number){
    if(!page||busy)return;const delta=event.shiftKey ? .02 : .002;
    const changes:Record<string,Point>={ArrowLeft:[-delta,0],ArrowRight:[delta,0],ArrowUp:[0,-delta],ArrowDown:[0,delta]};
    if(changes[event.key]){event.preventDefault();corner(index,page.points[index][0]+changes[event.key][0],page.points[index][1]+changes[event.key][1]);}
  }
  function move(index:number,delta:number){const next=[...pages];[next[index],next[index+delta]]=[next[index+delta],next[index]];setDraft(next);}
  function remove(id:string){const removed=pages.find(item=>item.id===id)!;discard([removed]);setDraft(pages.filter(item=>item.id!==id));setError("");}
  async function start(){
    if(busy||!validAll)return;setPhase("Menyiapkan ekspor…");setError("");
    const snapshot=pages.map(item=>({file:item.file,setting:settingOf(item)}));
    const form=new FormData();form.append("payload",JSON.stringify({kind:"document-scan",upload_ids:pages.map(item=>item.id),pages:pages.map(settingOf)}));
    try{const accepted=await request<Job>("/api/jobs",{method:"POST",body:form});setBackup(snapshot);setDraft([]);setJob(accepted);window.history.replaceState(null,"","/scan-dokumen/?"+new URLSearchParams({job:accepted.id}));}
    catch(reason){setError(reason instanceof Error?reason.message:"Ekspor gagal dimulai. Foto dan sudut tetap tersedia.");}
    finally{setPhase("");}
  }
  async function restore(){
    if(!backup||busy)return;const current=++version.current;const added:Page[]=[];setPhase("Memulihkan foto dan sudut…");setError("");
    try{
      for(const entry of backup){
        const form=new FormData();form.append("kind","document-scan");form.append("file",entry.file);
        const value=await request<Uploaded>("/api/uploads",{method:"POST",body:form});
        const item={...value,...settingOf(entry.setting),file:entry.file};
        if(current!==version.current){discard([...added,item]);return;}added.push(item);
      }
      setDraft(added);setSelected(added[0].id);setBackup(null);setJob(null);window.history.replaceState(null,"","/scan-dokumen/");
    }catch(reason){discard(added);if(current===version.current)setError(reason instanceof Error?reason.message:"Pemulihan gagal. Coba lagi.");}
    finally{if(current===version.current)setPhase("");}
  }
  const fileUrl=(key:string,download=false)=>API+"/api/jobs/"+job!.id+"/files/"+key+(download?"?download=1":"");
  return (
    <StudioShell
      activeTool="document-scan"
      category="Dokumen"
      title="Scan Dokumen"
      description="Luruskan foto ijazah, surat, atau catatan. Tentukan empat sudut dokumen, perjelas tampilannya, lalu susun menjadi PDF."
      maxWidth="wide"
    >
      <div className="ds-main">
      <label className="ds-upload"><Upload size={23}/><span><b>{pages.length?"Tambahkan foto halaman":"Pilih foto dokumen"}</b><small>JPG, PNG, WebP diam · Maks. 10 foto, 25 MB/file, 100 MB total · 20 MP/foto</small></span><input aria-label="Foto dokumen" type="file" accept=".jpg,.jpeg,.png,.webp" multiple disabled={busy} onChange={event=>{void uploadFiles(Array.from(event.target.files??[]));event.target.value="";}}/></label>
      {phase&&<p className="ds-status" role="status">{phase}</p>}
      {error&&<p className="ds-error" role="alert">{error}</p>}
      {!!pages.length&&<>
        <section className="ds-pages" aria-label="Susunan halaman"><h2>Susunan halaman <small>{pages.length}/10</small></h2><ol>{pages.map((item,index)=><li key={item.id} className={page?.id===item.id?"selected":""}><button type="button" disabled={busy} aria-pressed={page?.id===item.id} onClick={()=>{setSelected(item.id);setError("");}}><img src={API+item.preview_url} alt=""/><span><b>Halaman {index+1}</b><small>{item.filename}</small></span></button><div><button type="button" aria-label={`Naikkan halaman ${index+1}`} disabled={busy||index===0} onClick={()=>move(index,-1)}><ArrowUp size={15}/></button><button type="button" aria-label={`Turunkan halaman ${index+1}`} disabled={busy||index===pages.length-1} onClick={()=>move(index,1)}><ArrowDown size={15}/></button><button type="button" aria-label={`Hapus halaman ${index+1}`} disabled={busy} onClick={()=>remove(item.id)}><Trash2 size={15}/></button></div></li>)}</ol></section>
        {page&&<section className="ds-editor" aria-label="Editor foto dokumen"><div className="ds-source"><header><h2>Tentukan empat sudut</h2><span>Halaman {pages.indexOf(page)+1}</span></header><p>Geser titik ke tepi kertas. Tombol panah menggeser titik; Shift untuk langkah lebih besar.</p>
          <div className="ds-photo" ref={paper}><img src={API+page.preview_url} alt="Foto asli untuk menentukan sudut dokumen" draggable={false}/><svg viewBox="0 0 1000 1000" preserveAspectRatio="none" aria-hidden="true"><path d={`M0 0H1000V1000H0Z M${page.points.map(p=>p.map(v=>v*1000).join(" ")).join("L")}Z`} fillRule="evenodd"/><polygon points={page.points.map(p=>p.map(v=>v*1000).join(",")).join(" ")}/></svg>{page.points.map((point,index)=><button key={index} type="button" className="ds-corner" aria-label={`Sudut ${CORNERS[index].toLowerCase()}`} disabled={busy} style={{left:point[0]*100+"%",top:point[1]*100+"%"}} onPointerDown={event=>pointer(event,index)} onPointerMove={movePointer} onPointerUp={endPointer} onPointerCancel={endPointer} onLostPointerCapture={endPointer} onKeyDown={event=>keys(event,index)}>{index+1}</button>)}</div>
          <button type="button" className="secondary-button" disabled={busy} onClick={()=>update({points:fullPoints()})}>Gunakan seluruh foto</button>
          <details className="ds-coordinates"><summary>Atur koordinat sudut</summary><fieldset disabled={busy}>{page.points.map((point,index)=><div key={index}><b>{index+1}. {CORNERS[index]}</b>{[0,1].map(axis=><label key={axis}>{axis===0?"Kiri (%)":"Atas (%)"}<input aria-label={`${CORNERS[index]} ${axis===0?"kiri":"atas"} (%)`} type="number" min={0} max={100} step={.1} value={Math.round(point[axis]*10000)/100} onChange={event=>corner(index,axis===0?Number(event.target.value)/100:point[0],axis===1?Number(event.target.value)/100:point[1])}/></label>)}</div>)}</fieldset></details>
        </div><div className="ds-preview"><header><h2>Periksa hasil</h2><span>Pratinjau halaman aktif</span></header><div className="ds-settings"><label>Tampilan<select aria-label="Tampilan dokumen" disabled={busy} value={page.mode} onChange={event=>update({mode:event.target.value as Setting["mode"]})}><option value="color">Warna asli</option><option value="gray">Abu-abu diperjelas</option><option value="bw">Hitam putih</option></select></label><button type="button" className="secondary-button" disabled={busy} onClick={()=>update({rotation:(page.rotation+90)%360})}><RotateCw size={16}/>Putar hasil {page.rotation}°</button></div>
          {validation?<p className="ds-error" role="alert">{validation}</p>:previewError?<div className="ds-error" role="alert">{previewError}<button type="button" className="secondary-button" onClick={()=>setRetry(value=>value+1)}>Coba pratinjau lagi</button></div>:preview?.key===previewKey&&!dragging?<img className="ds-result-image" src={preview.url} alt="Pratinjau dokumen setelah diluruskan"/>:<div className="ds-preview-wait" role="status">{dragging?"Lepaskan titik untuk memperbarui hasil…":"Meluruskan pratinjau…"}</div>}
          <p className="ds-hint">Pastikan tulisan tidak terpotong. Mode hitam putih bisa menghilangkan tulisan tipis; gunakan warna atau abu-abu bila detail berkurang.</p>
        </div></section>}
        <footer className="ds-export"><div><b>{pages.length} halaman siap disusun</b><p>PDF gambar, tanpa teks OCR. Hasil mengikuti urutan di atas.</p></div><button type="button" className="primary-button" disabled={busy||!validAll||dragging} onClick={()=>void start()}><FileText size={17}/>Ekspor PDF</button></footer>
      </>}
      {!pages.length&&!job&&!phase&&<div className="ds-empty"><ScanLine size={56} strokeWidth={1}/><h2>Rapikan dokumen dari foto</h2><p>Mulai dengan foto yang terang dan seluruh tepi dokumennya terlihat. Empat sudut kamu tentukan sendiri agar potongannya sesuai.</p></div>}
      {job&&<section className="ds-output" aria-label="Hasil Scan Dokumen"><h2>{job.state==="completed"?"PDF scan selesai":"Status ekspor"}</h2><p role="status">{job.message}</p>{active&&<><progress max={1} value={job.progress} aria-label="Progres scan dokumen"/><button type="button" className="secondary-button" onClick={()=>{void request("/api/jobs/"+job.id+"/cancel",{method:"POST"}).catch(reason=>setError(reason.message));}}>Batalkan ekspor</button></>}
        {job.error&&<p className="ds-error" role="alert">{job.error}</p>}
        {job.state==="completed"&&job.result&&<><p>{job.result.pages} halaman · {(job.result.output_bytes/1048576).toFixed(2)} MB</p><img className="ds-output-image" src={fileUrl("preview")} alt="Halaman pertama PDF hasil" onError={()=>setError("Pratinjau hasil tidak tersedia. Coba unduh PDF atau buka kembali draf.")}/><a className="primary-button" href={fileUrl("result",true)}><Download size={16}/>Unduh PDF scan</a><p>{job.result.note}</p><div className="ds-next"><a target="_blank" rel="noopener noreferrer" href={`/ocr-studio/?source_scan=${job.id}`}>Ambil teks di OCR Studio</a><a target="_blank" rel="noopener noreferrer" href={`/pdf-studio/editor/?source_scan=${job.id}`}>Tambahkan teks & tanda tangan</a><a target="_blank" rel="noopener noreferrer" href="/pdf-studio/">Buka PDF Studio untuk kompres</a></div></>}
        {backup&&!active&&<button type="button" className="secondary-button" disabled={busy} onClick={()=>void restore()}>Buka kembali draf scan</button>}
        {backup&&!active&&<button type="button" className="ds-discard" disabled={busy} onClick={()=>{setBackup(null);setError("");}}>Buang draf scan</button>}
      </section>}
      {page && <div className="ds-next"><button type="button" className="secondary-button" disabled={busy || !!validation || dragging || preview?.key !== previewKey} onClick={() => { if (!preview || preview.key !== previewKey) return; try { openRedactionImage(preview.blob); } catch (reason) { setError(reason instanceof Error ? reason.message : "Gambar belum dapat diteruskan."); } }}>Sensor gambar pratinjau halaman aktif</button><small>Hanya gambar pratinjau halaman ini; tidak mengubah PDF scan atau halaman lainnya.</small></div>}
      <p className="ds-footnote">Maks. 8.192 piksel per sisi foto. Hasil diperkecil bila perlu ke sisi terpanjang 3.000 piksel dan maksimal 40 MP total. Draf hanya berada di tab ini; unduh hasil sebelum menutupnya. Salinan unggahan dibersihkan setelah ekspor; hasil mengikuti retensi tujuh hari. Pelurusan tidak dapat memulihkan tulisan buram atau bagian yang tidak terfoto.</p>
      </div>
    </StudioShell>
  );
}
