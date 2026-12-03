// Optional adapter for the existing user-owned authorization service.
// Source only: not deployed. All old routes delegate without change.
import existing from "../activation/protected-data/worker-protected-data.mjs";
import {handleOfflineLease} from "./offline-worker.mjs";
export default {
  fetch(request,env){
    if(new URL(request.url).pathname!=="/offline-lease")return existing.fetch(request,env);
    return handleOfflineLease(request,env,async (appID,hash)=>{
      return Boolean(await env.DB.prepare("SELECT 1 FROM licenses WHERE game = ? AND installation_hash = ? AND revoked = 0")
        .bind(appID,hash).first());
    });
  }
};
