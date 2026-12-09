"use client";

import { ArrowLeft, Camera, Download, Mic, Monitor, Pause, Play, ShieldCheck, Square, Trash2 } from "lucide-react";
import { useEffect,useRef,useState } from "react";
import { ToolNavigation } from "@/components/tool-navigation";
import { API,apiFetch } from "@/local-api";
import { type CaptureOptions,type PresentationRecorder,type RecorderState,prepareCapture } from "./recorder";
import { type Recording,type TrackKind,listRecordings,recordingBlobs,deleteRecording,whenRecorderIdle } from "./recording-store";
import { PracticePanel } from "./practice-panel";
import "./presentation-studio.css";

type Job={id:string;kind:string;state:string;message:string;progress:number;error?:string;result?:{duration:number;output_bytes:number;files:Record<string,{filename:string}>;note:string}};
const POSITIONS=[["bottom-right","Kanan bawah"],["bottom-left","Kiri bawah"],["top-right","Kanan atas"],["top-left","Kiri atas"]] as const;
const clock=(seconds:number)=>`${Math.floor(seconds/60).toString().padStart(2,"0")}:${Math.floor(seconds%60).toString().padStart(2,"0")}`;
async function request<T>(path:string,init?:RequestInit):Promise<T>{
  const response=await apiFetch(API+path,init);const data=await response.json().catch(()=>({}));
  if(!response.ok)throw new Error(typeof data.detail==="string"?data.detail:"Permintaan belum berhasil. Coba lagi.");return data;
}
function mediaError(reason:unknown){
  if(reason instanceof DOMException){
    if(reason.name==="NotAllowedError")return "Izin dibatalkan atau ditolak. Pilih sumber dan izinkan perangkat yang ingin direkam; kamu bisa menonaktifkan perangkat yang tidak diperlukan.";
    if(reason.name==="NotFoundError")return "Kamera atau mikrofon tidak ditemukan. Sambungkan perangkat atau nonaktifkan pilihan tersebut.";
    if(reason.name==="NotReadableError")return "Perangkat tidak dapat dibuka. Tutup aplikasi lain yang memakai perangkat lalu siapkan ulang.";
    if(reason.name==="OverconstrainedError")return "Perangkat yang dipilih tidak tersedia atau tidak mendukung pengaturan ini. Pilih perangkat default lalu coba lagi.";
  }
  return reason instanceof Error?reason.message:"Perekaman belum dapat dimulai. Siapkan ulang perangkat.";
}

export default function PresentationStudioPage(){
  const [ready,setReady]=useState(false);
  const [practice,setPractice]=useState(false);
  const [practiceValid,setPracticeValid]=useState(true);
  const [options,setOptions]=useState<CaptureOptions>({mode:"screen",camera:true,microphone:true,sourceAudio:false,microphoneId:"",cameraId:"",position:"bottom-right",cameraSize:25,cameraMirror:false});
  const [name,setName]=useState("");
  const [devices,setDevices]=useState<MediaDeviceInfo[]>([]);
  const [capture,setCapture]=useState<PresentationRecorder|null>(null);
  const [state,setState]=useState<RecorderState>("done");
  const [phase,setPhase]=useState("");
  const [elapsed,setElapsed]=useState(0);
  const [level,setLevel]=useState(0);
  const [micMuted,setMicMuted]=useState(false);
  const [sourceMuted,setSourceMuted]=useState(false);
  const [notice,setNotice]=useState("");
  const [error,setError]=useState("");
  const [records,setRecords]=useState<Recording[]>([]);
  const [current,setCurrent]=useState<Recording|null>(null);
  const [durable,setDurable]=useState(true);
  const [raw,setRaw]=useState<{primary:string;camera:string}|null>(null);
  const [job,setJob]=useState<Job|null>(null);
  const live=useRef<PresentationRecorder|null>(null);
  const controller=useRef<AbortController|null>(null);
  const mounted=useRef(true);
  const memory=useRef<{id:string;blobs:Record<TrackKind,Blob>}|null>(null);
  const mainVideo=useRef<HTMLVideoElement>(null);
  const cameraVideo=useRef<HTMLVideoElement>(null);
  const rawUrls=useRef<string[]>([]);
  const staged=useRef<string[]>([]);
  const active=["recording","paused","stopping"].includes(state);
  const jobActive=!!job&&["queued","running"].includes(job.state);
  const blocked=!ready||!!phase||active||jobActive;
  const settingsBlocked=blocked||!!capture;
  const drawingOptions=capture?.options??options;

  function revoke(){rawUrls.current.forEach(URL.revokeObjectURL);rawUrls.current=[];}
  function showRaw(blobs:Record<TrackKind,Blob>){revoke();const primary=blobs.primary.size?URL.createObjectURL(blobs.primary):"",camera=blobs.camera.size?URL.createObjectURL(blobs.camera):"";rawUrls.current=[primary,camera].filter(Boolean);setRaw({primary,camera});}
  function releaseUploads(){const ids=staged.current;staged.current=[];ids.forEach(id=>{void request("/api/uploads/"+id,{method:"DELETE"}).catch(()=>{});});}
  async function refresh(){try{const list=await listRecordings();if(mounted.current)setRecords(list);}catch(reason){if(mounted.current)setError(mediaError(reason));}}
  useEffect(()=>{
    mounted.current=true;setReady(true);void refresh();
    const stop=()=>live.current?.stop("Halaman ditutup. Hanya potongan yang sudah tersimpan yang dapat dipulihkan.");
    window.addEventListener("pagehide",stop);
    return ()=>{mounted.current=false;controller.current?.abort();live.current?.close();revoke();releaseUploads();window.removeEventListener("pagehide",stop);};
  },[]);
  useEffect(()=>{
    if(!active&&!phase&&!capture&&(durable||!current))return;
    const warn=(event:BeforeUnloadEvent)=>{event.preventDefault();event.returnValue="";};window.addEventListener("beforeunload",warn);return ()=>window.removeEventListener("beforeunload",warn);
  },[active,phase,capture,durable,current]);
  useEffect(()=>{
    const video=mainVideo.current,cam=cameraVideo.current;
    if(video){video.srcObject=capture?.main??null;if(capture)void video.play().catch(()=>setNotice("Pratinjau belum dapat diputar. Klik pemutar atau siapkan ulang perangkat."));}
    if(cam){cam.srcObject=capture?.camera??null;if(capture?.camera)void cam.play().catch(()=>{});}
    return ()=>{if(video)video.srcObject=null;if(cam)cam.srcObject=null;};
  },[capture]);
  useEffect(()=>{
    if(!capture)return;
    const samples=new Uint8Array(128);
    const timer=setInterval(()=>{setElapsed(capture.elapsed());if(capture.analyser){capture.analyser.getByteTimeDomainData(samples);setLevel(Math.min(1,Math.sqrt(samples.reduce((sum,value)=>sum+((value-128)/128)**2,0)/samples.length)*4));}},200);
    return ()=>clearInterval(timer);
  },[capture]);
  useEffect(()=>{
    const id=new URLSearchParams(window.location.search).get("job");if(!id)return;
    const abort=new AbortController();
    request<Job>("/api/jobs/"+encodeURIComponent(id),{signal:abort.signal}).then(value=>{if(abort.signal.aborted)return;if(value.kind!=="presentation")throw new Error("Pekerjaan ini bukan hasil Studio Presentasi.");setJob(value);}).catch(reason=>{if(!abort.signal.aborted)setError(mediaError(reason));});
    return ()=>abort.abort();
  },[]);
  useEffect(()=>{
    if(new URLSearchParams(window.location.search).get("practice")==="1"){
      setPractice(true);setOptions(old=>({...old,mode:"camera",sourceAudio:false}));
    }
  },[]);
  useEffect(()=>{
    if(!job||!jobActive)return;let keep=true;let timer:ReturnType<typeof setTimeout>;
    const poll=async()=>{try{
      const response=await apiFetch(API+"/api/jobs/"+job.id,{cache:"no-store"});if(!keep)return;
      if(response.status===404){setJob({...job,state:"failed",error:"Pekerjaan tidak tersedia. Coba lagi dari cadangan browser."});return;}
      if(!response.ok)throw new Error("Status MP4 belum dapat dibaca. Memeriksa kembali…");
      const value=await response.json();if(!keep)return;setJob(value);
      if(["queued","running"].includes(value.state))timer=setTimeout(poll,900);
    }catch(reason){if(keep){setError(mediaError(reason));timer=setTimeout(poll,2500);}}};
    void poll();return ()=>{keep=false;clearTimeout(timer);};
  },[job?.id,jobActive]);
  function changed(changes:Partial<CaptureOptions>){if(settingsBlocked)return;setOptions(old=>({...old,...changes}));setError("");}
  function workflow(value:boolean){
    if(settingsBlocked)return;setPractice(value);setError("");
    if(value)setOptions(old=>({...old,mode:"camera",sourceAudio:false}));
    const url=new URL(window.location.href);if(value)url.searchParams.set("practice","1");else url.searchParams.delete("practice");window.history.replaceState(null,"",url.pathname+url.search);
  }
  function mirrorCamera(value:boolean){
    if(blocked)return;
    if(capture&&state==="ready")capture.options={...capture.options,cameraMirror:value};
    setOptions(old=>({...old,cameraMirror:value}));setError("");
  }
  async function prepare(){
    if(blocked||capture)return;
    if(memory.current&&!durable){setError("Unduh file mentah yang belum tercadangkan lalu hapus salinan tab tersebut sebelum merekam lagi.");return;}
    setError("");setNotice("");setPhase("Pilih sumber dan izinkan perangkat…");
    const abort=new AbortController();controller.current=abort;
    try{
      const session=await prepareCapture({...options},{
        state:value=>{if(mounted.current){setState(value);if(value==="done"){setCapture(null);live.current=null;}}},
        notice:text=>{if(mounted.current)setNotice(text);},
        ready:(record,blobs,saved)=>{if(!mounted.current)return;memory.current={id:record.id,blobs};setDurable(saved);setCurrent(record);setElapsed(record.duration);showRaw(blobs);void refresh();setJob(null);window.history.replaceState(null,"","/presentation-studio/"+(practice?"?practice=1":""));},
      },abort.signal);
      if(abort.signal.aborted||!mounted.current){session.close();return;}
      live.current=session;setCapture(session);setState("ready");setElapsed(0);setMicMuted(false);setSourceMuted(false);
      const available=await navigator.mediaDevices.enumerateDevices().catch(()=>[]);if(mounted.current&&!abort.signal.aborted)setDevices(available);
    }catch(reason){if(mounted.current&&!abort.signal.aborted)setError(mediaError(reason));}
    finally{if(mounted.current&&controller.current===abort)setPhase("");}
  }
  function cancelPreparation(){controller.current?.abort();controller.current=null;setPhase("");}
  async function start(){if(!capture||blocked||state!=="ready"||(practice&&!practiceValid))return;setPhase("Menyiapkan cadangan lokal…");setError("");try{await capture.start(name);}catch(reason){setError(mediaError(reason));}finally{if(mounted.current)setPhase("");}}
  async function restore(record:Recording){
    if(blocked||capture)return;setPhase("Membaca cadangan lokal…");setError("");
    try{const blobs=await whenRecorderIdle(async()=>memory.current?.id===record.id?memory.current.blobs:recordingBlobs(record));if(!blobs.primary.size)throw new Error("Cadangan belum berisi potongan utama. Jika rekaman masih berjalan di tab lain, hentikan dari tab tersebut.");if(!mounted.current)return;const saved=memory.current?.id===record.id?durable:true;memory.current={id:record.id,blobs};setCurrent(record);setDurable(saved);showRaw(blobs);setJob(null);setNotice(record.state==="open"?"Sesi ini belum ditutup normal. Hanya potongan yang sudah tersimpan yang dapat dipulihkan; periksa hasil setelah dibuat MP4.":record.note);window.history.replaceState(null,"","/presentation-studio/"+(practice?"?practice=1":""));}
    catch(reason){if(mounted.current)setError(mediaError(reason));}finally{if(mounted.current)setPhase("");}
  }
  async function remove(record:Recording){
    if(blocked||capture)return;
    if(!window.confirm(`Hapus cadangan “${record.name}” dari browser ini? Pastikan hasil yang diperlukan sudah diunduh.`))return;
    setPhase("Menghapus cadangan…");
    try{await whenRecorderIdle(()=>deleteRecording(record.id));if(current?.id===record.id){revoke();memory.current=null;setCurrent(null);setRaw(null);setDurable(true);}await refresh();}
    catch(reason){setError(mediaError(reason));}finally{if(mounted.current)setPhase("");}
  }
  async function finalize(){
    if(!current||blocked||capture)return;setPhase("Mengirim salinan rekaman ke aplikasi lokal…");setError("");releaseUploads();
    try{
      const blobs=memory.current?.id===current.id?memory.current.blobs:await recordingBlobs(current);
      if(!blobs.primary.size)throw new Error("Potongan utama tidak tersedia. Pilih cadangan lain.");
      if(current.camera&&!blobs.camera.size)throw new Error("Potongan webcam belum tersedia. Unduh file utama yang masih ada dan periksa cadangan lain.");
      if(blobs.primary.size+blobs.camera.size>500*1048576)throw new Error("Rekaman melebihi 500 MB. Unduh file mentah; buat sesi yang lebih pendek berikutnya.");
      for(const [kind,blob] of [["primary",blobs.primary],["camera",blobs.camera]] as const){
        if(!blob.size)continue;const form=new FormData();form.append("kind","presentation");form.append("file",blob,kind+".webm");
        const uploaded=await request<{id:string}>("/api/uploads",{method:"POST",body:form});staged.current.push(uploaded.id);
        if(!mounted.current){releaseUploads();return;}
      }
      const form=new FormData();form.append("payload",JSON.stringify({kind:"presentation",upload_ids:staged.current,duration:Math.min(1800,Math.max(.1,current.duration)),position:current.position,camera_size:current.cameraSize,camera_delay:current.cameraDelay,camera_mirror:current.cameraMirror??false,camera_only:current.cameraOnly??false}));
      const accepted=await request<Job>("/api/jobs",{method:"POST",body:form});staged.current=[];
      if(mounted.current){setJob(accepted);window.history.replaceState(null,"","/presentation-studio/?"+new URLSearchParams({job:accepted.id,...(practice?{practice:"1"}:{})}));}
    }catch(reason){releaseUploads();if(mounted.current)setError(mediaError(reason));}finally{if(mounted.current)setPhase("");}
  }
  const result=job?.state==="completed"&&job.result?.files?.result?job.result:null;
  const resultUrl=job?API+"/api/jobs/"+job.id+"/files/result":"";
  return <div className="pr-shell">
    <header className="pr-top"><a href="/"><ArrowLeft size={15}/>Kembali ke MyTools</a><span><ShieldCheck size={15}/>Perekaman lokal</span></header>
    <div className="mobile-nav"><ToolNavigation activeTool="presentation"/></div>
    <div className="pr-layout"><aside className="sidebar"><ToolNavigation activeTool="presentation"/><div className="sidebar-tip"><strong>Periksa sebelum merekam</strong>Gunakan headset bila merekam suara layar dan mikrofon. Bagikan hanya layar atau jendela yang kamu perlukan.</div></aside>
    <main className="pr-main"><header className="pr-heading"><h1>Studio Presentasi</h1><p>Rekam penjelasanmu bersama layar dan webcam. Periksa sumber, mulai merekam, lalu simpan hasil sebagai MP4.</p></header>
      <nav className="pr-workflow" aria-label="Mode Studio Presentasi"><button type="button" aria-pressed={!practice} disabled={settingsBlocked} onClick={()=>workflow(false)}><Monitor size={16}/>Rekam biasa</button><button type="button" aria-pressed={practice} disabled={settingsBlocked} onClick={()=>workflow(true)}><Play size={16}/>Latihan presentasi</button></nav>
      <section className="pr-settings" aria-label="Sumber perekaman">{!practice?<div className="pr-modes"><button type="button" aria-pressed={options.mode==="screen"} disabled={settingsBlocked} onClick={()=>changed({mode:"screen"})}><Monitor size={19}/>Layar & presentasi</button><button type="button" aria-pressed={options.mode==="camera"} disabled={settingsBlocked} onClick={()=>changed({mode:"camera"})}><Camera size={19}/>Webcam saja</button></div>:<p className="pr-hint">Mode latihan memakai webcam dan mikrofon yang dipilih. Naskah tampil untuk dibaca dan tidak ikut masuk ke gambar rekaman. Latihan tanpa rekaman tidak membutuhkan izin perangkat.</p>}
        <fieldset disabled={settingsBlocked}><legend>Sertakan dalam rekaman</legend><label><input type="checkbox" checked={options.camera||options.mode==="camera"} disabled={settingsBlocked||options.mode==="camera"} onChange={event=>changed({camera:event.target.checked})}/>Webcam</label><label><input type="checkbox" checked={options.microphone} onChange={event=>changed({microphone:event.target.checked})}/>Mikrofon</label><label><input type="checkbox" checked={options.sourceAudio} disabled={settingsBlocked||options.mode!=="screen"} onChange={event=>changed({sourceAudio:event.target.checked})}/>Audio layar/tab jika tersedia</label></fieldset>
        <div className="pr-options"><label>Nama rekaman<input aria-label="Nama rekaman" value={name} maxLength={100} disabled={blocked||!!capture} placeholder="Contoh: Presentasi tugas akhir" onChange={event=>setName(event.target.value)}/></label><label>Kamera<select aria-label="Pilih kamera" disabled={settingsBlocked} value={options.cameraId} onChange={event=>changed({cameraId:event.target.value})}><option value="">Perangkat default</option>{devices.filter(device=>device.kind==="videoinput").map((device,index)=><option key={device.deviceId} value={device.deviceId}>{device.label||`Kamera ${index+1}`}</option>)}</select></label><label>Mikrofon<select aria-label="Pilih mikrofon" disabled={settingsBlocked} value={options.microphoneId} onChange={event=>changed({microphoneId:event.target.value})}><option value="">Perangkat default</option>{devices.filter(device=>device.kind==="audioinput").map((device,index)=><option key={device.deviceId} value={device.deviceId}>{device.label||`Mikrofon ${index+1}`}</option>)}</select></label></div>
        {options.mode==="screen"&&options.camera&&<div className="pr-camera-options"><label>Posisi webcam<select aria-label="Posisi webcam" disabled={settingsBlocked} value={options.position} onChange={event=>changed({position:event.target.value})}>{POSITIONS.map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label><label>Ukuran webcam<select aria-label="Ukuran webcam" disabled={settingsBlocked} value={options.cameraSize} onChange={event=>changed({cameraSize:Number(event.target.value)})}>{[20,25,30].map(value=><option key={value} value={value}>{value}% lebar video</option>)}</select></label></div>}
        {(options.mode==="camera"||options.camera)&&<div className="pr-camera-options"><label>Arah webcam<select aria-label="Arah webcam" disabled={blocked} value={options.cameraMirror?"mirror":"normal"} onChange={event=>mirrorCamera(event.target.value==="mirror")}><option value="normal">Normal — sesuai kamera</option><option value="mirror">Cermin — balik kiri dan kanan</option></select></label></div>}
        <p className="pr-hint">Arah webcam dapat diubah saat pratinjau, sebelum mulai merekam. Pilihan berlaku pada pratinjau dan MP4; file mentah tetap sesuai kamera. Izin diminta hanya saat memilih sumber. Perangkat tersedia setelah izin diberikan; tutup pratinjau untuk mengganti perangkat. Dukungan suara layar mengikuti sumber dan browser yang dipilih.</p>
      </section>
      {error&&<p className="pr-error" role="alert">{error}</p>}{notice&&<p className="pr-notice" role="status">{notice}</p>}
      <div className={practice?"pr-rehearsal-layout":undefined}><PracticePanel visible={practice} recordingState={state} recordingElapsed={elapsed} onPauseRecording={()=>capture?.pause()} onResumeRecording={()=>capture?.resume()} onStopRecording={()=>capture?.stop()} onValidityChange={setPracticeValid}/><section className="pr-workspace" aria-label="Perekaman presentasi"><header><div><b>{state==="recording"?"Sedang merekam":state==="paused"?"Rekaman dijeda":capture?"Pratinjau perangkat":"Siapkan rekaman"}</b><span>{capture?`${capture.microphone?"Mikrofon tersedia":"Tanpa mikrofon"} · ${capture.sourceAudio?"Audio sumber tersedia":"Tanpa audio sumber"}`:"Pilih sumber sebelum mulai"}</span></div><output aria-label="Durasi rekaman" className={state==="recording"?"pr-clock recording":"pr-clock"}>{clock(elapsed)}</output></header>
        <div className="pr-stage">{capture?<><video ref={mainVideo} style={{transform:drawingOptions.mode==="camera"&&drawingOptions.cameraMirror?"scaleX(-1)":undefined}} autoPlay muted playsInline aria-label="Pratinjau sumber utama"/>{capture.camera&&<video ref={cameraVideo} className={`pr-camera ${drawingOptions.position}`} style={{width:drawingOptions.cameraSize+"%",transform:drawingOptions.cameraMirror?"scaleX(-1)":undefined}} autoPlay muted playsInline aria-label="Pratinjau webcam"/>}</>:<div className="pr-stage-empty">{practice?<Camera size={52} strokeWidth={1}/>:<Monitor size={52} strokeWidth={1}/>}<h2>{practice?"Rekam latihanmu dengan webcam":"Layar dan penjelasan, dalam satu rekaman"}</h2><p>{practice?"Pilih sumber untuk memeriksa webcam dan mikrofon, lalu mulai merekam. Naskah hanya tampil untuk dibaca; tidak masuk ke video.":"Pilih tab, jendela, atau layar melalui dialog browser. Untuk menghindari tampilan berulang, bagikan jendela materi presentasimu."}</p></div>}{state==="paused"&&<div className="pr-paused">Dijeda — layar dan webcam tidak direkam</div>}</div>
        <div className="pr-controls">{!capture?<button type="button" className="primary-button" disabled={blocked} onClick={()=>void prepare()}><Monitor size={17}/>Pilih sumber & periksa</button>:<>
          {state==="ready"&&<button type="button" className="primary-button" disabled={blocked||(practice&&!practiceValid)} onClick={()=>void start()}><Play size={17}/>Mulai merekam</button>}
          {state==="recording"&&<button type="button" className="secondary-button" onClick={()=>capture.pause()}><Pause size={17}/>Jeda</button>}
          {state==="paused"&&<button type="button" className="primary-button" onClick={()=>capture.resume()}><Play size={17}/>Lanjutkan</button>}
          {active&&<button type="button" className="pr-stop" disabled={state==="stopping"} onClick={()=>capture.stop()}><Square size={15}/>{state==="stopping"?"Menyimpan potongan…":"Berhenti & simpan"}</button>}
          {state==="ready"&&<button type="button" className="secondary-button" disabled={!!phase} onClick={()=>{capture.close();live.current=null;setCapture(null);setState("done");setLevel(0);}}>Tutup pratinjau</button>}
          {capture.microphone&&<button type="button" className="secondary-button" disabled={state==="stopping"} aria-pressed={micMuted} onClick={()=>{capture.microphone!.enabled=micMuted;setMicMuted(!micMuted);}}><Mic size={15}/>{micMuted?"Aktifkan mikrofon":"Bisukan mikrofon"}</button>}
          {capture.sourceAudio&&<button type="button" className="secondary-button" disabled={state==="stopping"} aria-pressed={sourceMuted} onClick={()=>{capture.sourceAudio!.enabled=sourceMuted;setSourceMuted(!sourceMuted);}}>{sourceMuted?"Aktifkan audio sumber":"Bisukan audio sumber"}</button>}
          {capture.analyser&&<label className="pr-meter">Level suara<meter aria-label="Level suara" min={0} max={1} value={level}/></label>}
        </>}</div>
        {phase&&<p className="pr-phase" role="status">{phase}{phase.startsWith("Pilih sumber")&&<button type="button" className="secondary-button" onClick={cancelPreparation}>Batalkan persiapan</button>}</p>}
      </section></div>
      {current&&raw&&<section className="pr-saved" aria-label="Rekaman tersimpan"><header><h2>{current.name}</h2><span>{clock(current.duration)} · {(current.bytes/1048576).toFixed(2)} MB</span></header><p>{durable?"Potongan rekaman dicadangkan di browser ini. Buat MP4 untuk menyatukan layar, webcam, dan audio.":"Cadangan belum lengkap. File mentah masih ada di tab ini; unduh sebelum menutup tab."}</p>{current.note&&<p className="pr-notice">{current.note}</p>}
        <div className="pr-raw">{raw.primary&&<a href={raw.primary} download="rekaman-utama.webm"><Download size={15}/>Unduh utama mentah</a>}{raw.camera&&<a href={raw.camera} download="rekaman-webcam.webm"><Download size={15}/>Unduh webcam mentah</a>}</div>
        <button type="button" className="primary-button" disabled={blocked||!!capture||!raw.primary} onClick={()=>void finalize()}>Buat MP4 gabungan</button><small>WebM mentah adalah cadangan terpisah. Sesi yang terputus mungkin kehilangan potongan terakhir; periksa hasil pemulihan.</small>
      </section>}
      {job&&<section className="pr-result" aria-label="Hasil MP4"><h2>{result?"MP4 siap diunduh":"Pembuatan MP4"}</h2><p role="status">{job.message}</p>{jobActive&&<><progress max={1} value={job.progress} aria-label="Progres MP4"/><button type="button" className="secondary-button" onClick={()=>{void request("/api/jobs/"+job.id+"/cancel",{method:"POST"}).catch(reason=>setError(mediaError(reason)));}}>Batalkan pembuatan MP4</button></>}{job.error&&<p className="pr-error" role="alert">{job.error} Cadangan browser tetap tersedia.</p>}{result&&<><video src={resultUrl} controls preload="metadata" aria-label="Hasil rekaman MP4" onError={()=>setError("Video hasil tidak dapat diputar. Coba unduh MP4 atau buat ulang dari cadangan.")}/><a className="primary-button" href={resultUrl+"?download=1"}><Download size={16}/>Unduh MP4</a><p>{clock(result.duration)} · {(result.output_bytes/1048576).toFixed(2)} MB · {result.note}</p><div className="pr-next"><a href={`/video-studio/?presentation_job=${job.id}`} target="_blank" rel="noopener noreferrer">Potong / kompres di Video Studio</a><a href="/?tool=transcription" target="_blank" rel="noopener noreferrer">Buka Transkripsi — pilih MP4 yang sudah diunduh</a></div></>}</section>}
      <section className="pr-history" aria-label="Cadangan browser"><header><h2>Cadangan di browser ini</h2><button type="button" className="secondary-button" disabled={blocked} onClick={()=>void refresh()}>Muat ulang daftar</button></header><p>Cadangan tersimpan pada browser dan alamat MyTools ini sampai kamu menghapusnya. Unduh hasil penting; browser dapat menghapus penyimpanan saat ruang menipis atau data situs dibersihkan.</p>{!records.length?<p>Belum ada cadangan lokal.</p>:<ol>{records.map(record=><li key={record.id}><div><b>{record.name}</b><span>{new Date(record.createdAt).toLocaleString("id-ID")} · {(record.bytes/1048576).toFixed(2)} MB · {record.state==="open"?"Sesi terbuka / terputus":"Selesai"}</span></div><button type="button" className="secondary-button" disabled={blocked||!!capture} onClick={()=>void restore(record)}>Buka cadangan</button><button type="button" aria-label={`Hapus cadangan ${record.name}`} disabled={blocked||!!capture} onClick={()=>void remove(record)}><Trash2 size={16}/></button></li>)}</ol>}</section>
      <p className="pr-footnote">Maksimal 30 menit merekam, 60 menit termasuk jeda, dan sekitar 400 MB per sesi. Penggabungan MP4 diproses lokal pada 720p/30 fps; hasil aplikasi mengikuti retensi tujuh hari. Potongan belum sempat tersimpan bisa hilang saat browser/perangkat mati. Jangan kunci perangkat atau tutup sumber yang dibagikan saat merekam. Naskah latihan hanya berada di tab ini; unduh TXT untuk memakainya kembali.</p>
    </main></div>
  </div>;
}
