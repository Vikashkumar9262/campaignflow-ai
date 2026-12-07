const BASE = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/,'');
export async function request(token,path,method='GET',data, raw=false) {
  const res = await fetch(`${BASE}/api${path}`, {method,headers:{Authorization:`Bearer ${token}`,...(data!==undefined?{'Content-Type':'application/json'}:{})},...(data!==undefined?{body:JSON.stringify(data)}:{})});
  if(!res.ok){let detail;try{detail=(await res.json()).detail}catch{detail=res.statusText}throw new Error(typeof detail==='string'?detail:JSON.stringify(detail));}
  return raw?res.blob():res.json();
}
