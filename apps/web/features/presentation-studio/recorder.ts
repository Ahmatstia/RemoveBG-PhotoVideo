import { type Recording, type TrackKind, saveChunk, saveRecording } from "./recording-store";

export type CaptureOptions = { mode:"screen"|"camera"; camera:boolean; microphone:boolean; sourceAudio:boolean; microphoneId:string; cameraId:string; position:string; cameraSize:number; cameraMirror:boolean };
export type RecorderState = "ready"|"recording"|"paused"|"stopping"|"done";
type Callbacks = { state:(state:RecorderState)=>void; notice:(text:string)=>void; ready:(record:Recording,blobs:Record<TrackKind,Blob>,durable:boolean)=>void };
const MAX_BYTES=400*1024**2;

export async function prepareCapture(options:CaptureOptions,callbacks:Callbacks,signal:AbortSignal) {
  const streams:MediaStream[]=[];
  let audio:AudioContext|null=null;
  try {
    if(!window.isSecureContext || !navigator.mediaDevices?.getUserMedia || typeof MediaRecorder==="undefined") throw new Error("Perekaman membutuhkan browser yang mendukung, pada localhost atau HTTPS. Gunakan Chrome/Edge desktop terbaru.");
    const mime=["video/webm;codecs=vp8,opus","video/webm;codecs=vp8"].find(type=>MediaRecorder.isTypeSupported(type));
    if(!mime)throw new Error("Browser belum mendukung rekaman WebM VP8. Gunakan Chrome/Edge desktop.");
    if(options.mode==="screen"&&!navigator.mediaDevices.getDisplayMedia)throw new Error("Browser ini belum mendukung perekaman layar. Gunakan Chrome/Edge desktop atau pilih Webcam saja.");
    // Keep the display picker inside the original user gesture, before storage/other awaits.
    const display=options.mode==="screen" ? await navigator.mediaDevices.getDisplayMedia({video:{width:{ideal:1280,max:1920},height:{ideal:720,max:1080},frameRate:{ideal:30,max:30}},audio:options.sourceAudio}) : null;
    if(display)streams.push(display);
    if(signal.aborted)throw new DOMException("Persiapan dibatalkan.","AbortError");
    const needsCamera=options.mode==="camera"||options.camera;
    const devices=needsCamera||options.microphone ? await navigator.mediaDevices.getUserMedia({
      video:needsCamera?{width:{ideal:1280,max:1920},height:{ideal:720,max:1080},frameRate:{ideal:30,max:30},...(options.cameraId?{deviceId:{exact:options.cameraId}}:{})}:false,
      audio:options.microphone?{echoCancellation:true,noiseSuppression:true,...(options.microphoneId?{deviceId:{exact:options.microphoneId}}:{})}:false,
    }):null;
    if(devices)streams.push(devices);
    if(signal.aborted)throw new DOMException("Persiapan dibatalkan.","AbortError");
    const video=(display??devices)?.getVideoTracks()[0];
    if(!video)throw new Error("Sumber video tidak tersedia.");
    const main=new MediaStream([video]);
    const audioTracks=[...(display?.getAudioTracks()??[]),...(devices?.getAudioTracks()??[])];
    let analyser:AnalyserNode|null=null;
    if(audioTracks.length){
      audio=new AudioContext();const destination=audio.createMediaStreamDestination();analyser=audio.createAnalyser();analyser.fftSize=256;
      for(const track of audioTracks){const source=audio.createMediaStreamSource(new MediaStream([track]));const gain=audio.createGain();gain.gain.value=audioTracks.length>1?.65:1;source.connect(gain).connect(analyser);}
      analyser.connect(destination);main.addTrack(destination.stream.getAudioTracks()[0]);
    }
    if(display&&options.sourceAudio&&!display.getAudioTracks().length)callbacks.notice("Browser tidak memberikan audio sumber. Rekaman memakai mikrofon bila diaktifkan. Untuk suara tab, pilih tab dan centang bagikan audio pada dialog browser.");
    return new PresentationRecorder(options,callbacks,streams,main,display&&options.camera&&devices?new MediaStream(devices.getVideoTracks()):null,devices?.getAudioTracks()[0]??null,display?.getAudioTracks()[0]??null,audio,analyser,mime);
  }catch(error){streams.forEach(stream=>stream.getTracks().forEach(track=>track.stop()));if(audio)void audio.close().catch(()=>{});throw error;}
}

export class PresentationRecorder {
  private recorders:MediaRecorder[]=[];
  private started=new Set<MediaRecorder>();
  private chunks:Record<TrackKind,Blob[]>={primary:[],camera:[]};
  private chain:Promise<void>=Promise.resolve();
  private record:Recording|null=null;
  private durable=true;
  private stopping=false;
  private ended=0;
  private finalizing=false;
  private state:RecorderState="ready";
  private elapsedMs=0;
  private runningSince=0;
  private wallStart=0;
  private watch:ReturnType<typeof setInterval>|null=null;
  private unmuteTimers:ReturnType<typeof setTimeout>[]=[];
  private unlock:(()=>void)|null=null;
  private starting=false;
  private closed=false;
  constructor(public options:CaptureOptions,private callbacks:Callbacks,private streams:MediaStream[],public main:MediaStream,public camera:MediaStream|null,public microphone:MediaStreamTrack|null,public sourceAudio:MediaStreamTrack|null,private audio:AudioContext|null,public analyser:AnalyserNode|null,private mime:string) {
    audio?.addEventListener("statechange",()=>{
      if(!this.closed&&["recording","paused"].includes(this.state)&&audio.state!=="running")this.stop("Pemrosesan audio terhenti. Rekaman dihentikan dan bagian yang tersedia disimpan; periksa audio sebelum digunakan.");
    });
    for(const stream of streams)for(const track of stream.getTracks()){
      track.addEventListener("ended",()=>{if(this.closed)return;if(this.recorders.length)this.stop("Sumber layar atau perangkat terputus. Bagian yang sudah terekam disimpan.");else{this.close();callbacks.notice("Sumber terputus. Siapkan perangkat kembali sebelum merekam.");callbacks.state("done");}});
      let timer:ReturnType<typeof setTimeout>|null=null;
      track.addEventListener("mute",()=>{if(this.closed)return;callbacks.notice("Sumber sementara berhenti mengirim data. Buka kembali layar/perangkat yang dibagikan.");timer=setTimeout(()=>{if(track.muted&&this.recorders.length)this.stop("Sumber tidak mengirim data selama 10 detik. Rekaman dihentikan dan disimpan.");},10000);this.unmuteTimers.push(timer);});
      track.addEventListener("unmute",()=>{if(timer)clearTimeout(timer);});
    }
  }
  elapsed(){return (this.elapsedMs+(this.state==="recording"?performance.now()-this.runningSince:0))/1000;}
  private transition(state:RecorderState){this.state=state;this.callbacks.state(state);}
  async start(name:string) {
    if(this.starting||this.state!=="ready"||this.closed)return;
    this.starting=true;
    try{
      if(!navigator.locks)throw new Error("Browser belum mendukung penguncian rekaman. Gunakan Chrome/Edge desktop.");
      await new Promise<void>((resolve,reject)=>{
        void navigator.locks.request("mytools-presentation-recording",{ifAvailable:true},async lock=>{
          if(!lock){reject(new Error("Rekaman sedang berjalan di tab MyTools lain. Hentikan rekaman tersebut dahulu."));return;}
          await new Promise<void>(release=>{this.unlock=release;resolve();});
        }).catch(reject);
      });
      if(this.closed)throw new Error("Sumber sudah ditutup. Siapkan ulang perangkat.");
      if(this.audio){
        let timer:ReturnType<typeof setTimeout>|undefined;
        try{await Promise.race([this.audio.resume(),new Promise<never>((_,reject)=>{timer=setTimeout(()=>reject(new Error("Audio belum aktif setelah 8 detik. Tutup pratinjau, periksa perangkat lalu coba kembali.")),8000);})]);}
        finally{clearTimeout(timer);}
        if(this.audio.state!=="running")throw new Error("Audio belum aktif. Coba mulai kembali atau periksa izin suara browser.");
      }
      if(this.streams.some(stream=>stream.getTracks().some(track=>track.readyState!=="live")))throw new Error("Salah satu perangkat sudah terputus. Siapkan ulang sumber.");
      this.record={id:crypto.randomUUID(),name:name.trim().slice(0,100)||"Rekaman presentasi",createdAt:Date.now(),state:"open",duration:0,bytes:0,camera:!!this.camera,position:this.options.position,cameraSize:this.options.cameraSize,cameraDelay:0,cameraMirror:this.options.cameraMirror,cameraOnly:this.options.mode==="camera",primaryChunks:0,cameraChunks:0,note:""};
      await saveRecording(this.record);
      if(this.closed)throw new Error("Persiapan telah ditutup.");
      for(const [kind,stream] of [["primary",this.main],["camera",this.camera]] as const){
        if(!stream)continue;
        const recorder=new MediaRecorder(stream,{mimeType:this.mime,videoBitsPerSecond:kind==="primary"?2_500_000:700_000,audioBitsPerSecond:128_000});
        recorder.ondataavailable=event=>{
          if(!event.data.size||!this.record)return;
          const index=this.chunks[kind].length;this.chunks[kind].push(event.data);
          this.record.bytes+=event.data.size;this.record.duration=Math.min(1800,Math.max(.1,this.elapsed()));
          this.record[kind==="primary"?"primaryChunks":"cameraChunks"]++;
          const snapshot={...this.record};
          this.chain=this.chain.then(async()=>{if(this.durable)await saveChunk(snapshot,kind,index,event.data);}).catch(()=>{
            this.durable=false;this.callbacks.notice("Cadangan browser gagal disimpan. Rekaman dihentikan; unduh file mentah yang masih ada di tab ini sebelum menutupnya.");this.stop();
          });
          if(this.record.bytes>=MAX_BYTES)this.stop("Batas 400 MB tercapai. Rekaman dihentikan; simpan hasil sebelum melanjutkan sesi baru.");
        };
        recorder.onerror=()=>this.stop("Perekam mengalami gangguan. Periksa dan unduh bagian yang tersedia.");
        recorder.onstop=()=>{this.ended++;if(!this.stopping)this.stop("Perekam berhenti. Bagian yang tersedia disimpan.");if(this.ended===this.recorders.length)void this.finish();};
        this.recorders.push(recorder);
      }
      this.wallStart=performance.now();this.runningSince=this.wallStart;this.transition("recording");
      for(let i=0;i<this.recorders.length;i++){
        this.recorders[i].start(1000);
        this.started.add(this.recorders[i]);
        if(i===1)this.record.cameraDelay=Math.min(1,(performance.now()-this.wallStart)/1000);
      }
      this.watch=setInterval(()=>{if(this.elapsed()>=1800||performance.now()-this.wallStart>=3600_000)this.stop("Batas sesi tercapai (30 menit merekam atau 60 menit termasuk jeda). Bagian yang tersedia disimpan.");},250);
    }catch(error){
      if(this.recorders.length){this.stop("Rekaman tidak dapat dimulai sepenuhnya. Periksa cadangan yang tersedia.");}
      else{this.unlock?.();this.unlock=null;}
      throw error;
    }finally{this.starting=false;}
  }
  pause(){
    if(this.state!=="recording"||this.stopping)return;
    this.elapsedMs+=performance.now()-this.runningSince;
    this.transition("paused");
    try{this.recorders.forEach(recorder=>recorder.pause());}catch{this.stop("Jeda gagal diterapkan pada seluruh sumber. Rekaman dihentikan agar hasil tetap konsisten.");}
  }
  resume(){
    if(this.state!=="paused"||this.stopping)return;
    try{this.recorders.forEach(recorder=>recorder.resume());this.runningSince=performance.now();this.transition("recording");}catch{this.stop("Rekaman tidak dapat dilanjutkan. Bagian yang tersedia disimpan.");}
  }
  stop(note=""){
    if(this.stopping||this.finalizing)return;
    if(!this.recorders.length){this.close();return;}
    if(this.state==="recording")this.elapsedMs+=performance.now()-this.runningSince;
    this.stopping=true;if(note){if(this.record)this.record.note=note;this.callbacks.notice(note);}
    this.transition("stopping");if(this.watch)clearInterval(this.watch);
    for(const recorder of this.recorders){if(recorder.state!=="inactive")recorder.stop();else if(!this.started.has(recorder))this.ended++;}
    if(this.ended===this.recorders.length)void this.finish();
  }
  private async finish(){
    if(this.finalizing||!this.record)return;this.finalizing=true;
    this.releaseDevices();
    await this.chain;
    this.record.duration=Math.min(1800,Math.max(.1,this.elapsedMs/1000));this.record.state="complete";
    if(!this.chunks.primary.some(chunk=>chunk.size)){this.record.note="Rekaman utama belum berisi data. Sesi mungkin terlalu singkat atau sumber belum mengirim gambar; mulai ulang dan tunggu pratinjau bergerak sebelum merekam.";this.callbacks.notice(this.record.note);}
    if(this.durable){try{await saveRecording(this.record);}catch{this.durable=false;this.callbacks.notice("Rekaman masih tersedia di tab, tetapi cadangan belum lengkap. Unduh file mentah sebelum menutup tab.");}}
    const blobs={primary:new Blob(this.chunks.primary,{type:"video/webm"}),camera:new Blob(this.chunks.camera,{type:"video/webm"})};
    this.chunks={primary:[],camera:[]};
    this.unlock?.();this.unlock=null;this.transition("done");this.callbacks.ready({...this.record},blobs,this.durable);
  }
  private releaseDevices(){
    this.closed=true;this.unmuteTimers.forEach(clearTimeout);
    this.streams.forEach(stream=>stream.getTracks().forEach(track=>track.stop()));
    this.main.getTracks().forEach(track=>track.stop());if(this.audio)void this.audio.close().catch(()=>{});
  }
  close(){if(this.recorders.length&&!this.finalizing){this.stop("Sesi ditutup. Cadangan yang sudah tersimpan dapat dibuka kembali.");return;}this.releaseDevices();this.unlock?.();this.unlock=null;}
}
