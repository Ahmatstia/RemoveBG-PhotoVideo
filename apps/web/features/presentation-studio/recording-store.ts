export type Recording = {
  id: string; name: string; createdAt: number; state: "open" | "complete";
  duration: number; bytes: number; camera: boolean; position: string; cameraSize: number; cameraDelay: number;
  cameraMirror?: boolean; cameraOnly?: boolean;
  primaryChunks: number; cameraChunks: number; note: string;
};
export type TrackKind = "primary" | "camera";
const DB_NAME = "mytools-presentation-v1";
export async function whenRecorderIdle<T>(action:()=>Promise<T>):Promise<T> {
  if(!navigator.locks)throw new Error("Gunakan browser yang mendukung penguncian rekaman lokal.");
  return navigator.locks.request("mytools-presentation-recording",{ifAvailable:true},async lock=>{
    if(!lock)throw new Error("Rekaman sedang berjalan di tab MyTools lain. Hentikan rekaman sebelum membuka atau menghapus cadangan.");
    return action();
  });
}

async function database(): Promise<IDBDatabase> {
  return new Promise((resolve,reject)=>{
    const request=indexedDB.open(DB_NAME,1);
    request.onupgradeneeded=()=>{
      const db=request.result;
      db.createObjectStore("recordings",{keyPath:"id"});
      db.createObjectStore("chunks",{keyPath:["id","track","index"]});
    };
    request.onerror=()=>reject(new Error("Cadangan browser tidak dapat dibuka. Periksa izin penyimpanan atau ruang kosong browser."));
    request.onblocked=()=>reject(new Error("Penyimpanan sedang diperbarui di tab lain. Tutup tab Studio Presentasi lainnya lalu coba lagi."));
    request.onsuccess=()=>resolve(request.result);
  });
}
async function transaction(stores:string[],mode:IDBTransactionMode,action:(tx:IDBTransaction)=>void) {
  const db=await database();
  try {
    await new Promise<void>((resolve,reject)=>{
      const tx=db.transaction(stores,mode);
      tx.oncomplete=()=>resolve();tx.onabort=()=>reject(new Error("Cadangan gagal disimpan. Rekaman dihentikan; unduh bagian yang masih tersedia sebelum menutup tab."));
      tx.onerror=()=>{};
      try{action(tx);}catch(error){tx.abort();reject(error);}
    });
  }finally{db.close();}
}
export function saveRecording(record:Recording) {
  return transaction(["recordings"],"readwrite",tx=>{tx.objectStore("recordings").put(record);});
}
export function saveChunk(record:Recording,track:TrackKind,index:number,blob:Blob) {
  return transaction(["recordings","chunks"],"readwrite",tx=>{
    tx.objectStore("chunks").put({id:record.id,track,index,blob});tx.objectStore("recordings").put(record);
  });
}
export async function listRecordings():Promise<Recording[]> {
  const db=await database();
  try{return await new Promise((resolve,reject)=>{
    const request=db.transaction("recordings").objectStore("recordings").getAll();
    request.onsuccess=()=>resolve((request.result as Recording[]).sort((a,b)=>b.createdAt-a.createdAt));request.onerror=()=>reject(new Error("Daftar cadangan belum dapat dibaca."));
  });}finally{db.close();}
}
export async function recordingBlobs(record:Recording):Promise<Record<TrackKind,Blob>> {
  const db=await database();
  try{return await new Promise((resolve,reject)=>{
    const result:Record<TrackKind,Blob[]>={primary:[],camera:[]};
    const tx=db.transaction("chunks");
    const range=IDBKeyRange.bound([record.id],[record.id,[]]);
    const request=tx.objectStore("chunks").openCursor(range);
    request.onsuccess=()=>{const cursor=request.result;if(!cursor)return;const item=cursor.value;result[item.track as TrackKind].push(item.blob);cursor.continue();};
    tx.oncomplete=()=>resolve({primary:new Blob(result.primary,{type:"video/webm"}),camera:new Blob(result.camera,{type:"video/webm"})});
    tx.onabort=()=>reject(new Error("Cadangan tidak dapat dibaca. Jangan hapus cadangan; coba lagi."));
  });}finally{db.close();}
}
export async function deleteRecording(id:string) {
  await transaction(["recordings","chunks"],"readwrite",tx=>{
    tx.objectStore("recordings").delete(id);
    tx.objectStore("chunks").delete(IDBKeyRange.bound([id],[id,[]]));
  });
}
