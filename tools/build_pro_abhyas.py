#!/usr/bin/env python3
"""Add the UC app hooks to Pro-Abhyas single-task test HTMLs.

The hooks only act when the page is opened from the UC app, i.e. the URL carries
the assessmentTrackingId / chapterTrackingId query params (added by
provider-training-service). On finish the hook builds
{assessmentTrackingId, chapterTrackingId, score:{received,total}}, base64url-encodes
it into flowType=html.<...> and returns via the app-training complete screen.
Opened any other way, the page behaves exactly like the original.

Usage:
  build_pro_abhyas.py <deeplink_base> <out_dir> <html> [<html> ...]

  deeplink_base  the full deeplink prefix the encoded flowType is appended to:
                 dev:  ucprovider://open/rn_page?route=appTraining/completeScreen&flowType=
                 prod: https://partnerapp.urbanclap.com/rn_page?route=appTraining/completeScreen&flowType=
"""
import json
import os
import sys

HEAD_HOOK = """<script>/* UC app: open without a Pro-Abhyas login or the shared bundle files */
(function(){try{
 var q=new URLSearchParams(location.search);
 if(!q.get('assessmentTrackingId'))return;
 if(!localStorage.getItem('pa_user'))localStorage.setItem('pa_user',JSON.stringify({guest:true}));
 localStorage.setItem('pa_lang',JSON.stringify(q.get('lang')==='hi'?'hing':'en'));
 var emptyBank=function(){return new Response('{}',{status:200,headers:{'Content-Type':'application/json'}});};
 var fetchOriginal=window.fetch;
 window.fetch=function(u){
  if(String(u).indexOf('question_bank.json')===0){
   return fetchOriginal.apply(this,arguments).then(function(r){return r.ok?r:emptyBank();},emptyBank);
  }
  return fetchOriginal.apply(this,arguments);
 };
 window.addEventListener('DOMContentLoaded',function(){
  if(!window.fmtIST)window.fmtIST=function(t){return new Date(t).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'});};
 });
 if(!window.fmtIST)window.fmtIST=function(t){return new Date(t).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'});};
}catch(e){}})();
</script>"""

TAIL_HOOK = """
/* UC app: once the test is finished, return via the app-training complete screen with the score.
   The score is stored by the UC backend, so the Pro-Abhyas trainer form is not sent. */
(function(){try{
 var q=new URLSearchParams(location.search);
 var assessmentTrackingId=q.get('assessmentTrackingId'),chapterTrackingId=q.get('chapterTrackingId');
 if(!assessmentTrackingId)return;
 var DEEPLINK_BASE=__DEEPLINK_BASE__;
 var b64url=function(s){return btoa(s).split('+').join('-').split('/').join('_').replace(/=+$/,'');};
 var completionUrl=null;
 var buildCompletionUrl=function(){
  var sc=evalScores();
  var payload={assessmentTrackingId:assessmentTrackingId,chapterTrackingId:chapterTrackingId,score:{received:sc.total,total:sc.max}};
  return DEEPLINK_BASE+encodeURIComponent('html.'+b64url(JSON.stringify(payload)));
 };
 var linkify=function(){
  if(!completionUrl)return;
  document.querySelectorAll('button[data-e="leave"]').forEach(function(b){
   var a=document.createElement('a');
   a.className=b.className;a.href=completionUrl;a.style.textDecoration='none';
   a.textContent=L('Continue','Aage badhein');
   b.replaceWith(a);
  });
 };
 flushTests=function(){return Promise.resolve();};
 var finishOriginal=evalFinish;
 evalFinish=function(){
  var r=finishOriginal.apply(this,arguments);
  try{if(E&&E.phase==='result'){
   var attemptId=E.id;
   lsSet('pa-test-outbox',lsGet('pa-test-outbox',[]).filter(function(x){return x.id!==attemptId;}));
   E.submit='uc_app';
   completionUrl=buildCompletionUrl();
   render();
   setTimeout(function(){location.href=completionUrl;},2500);
  }}catch(e){}
  return r;
 };
 var leaveOriginal=evalLeave;
 evalLeave=function(){if(completionUrl){location.href=completionUrl;return;}return leaveOriginal.apply(this,arguments);};
 var renderOriginal=render;
 render=function(){var r=renderOriginal.apply(this,arguments);linkify();return r;};
}catch(e){}})();
"""

MAIN_SCRIPT_END = "})();\n</script>"


def build(src: str, deeplink_base: str) -> str:
    html = open(src, encoding="utf-8").read()
    head_at = html.find("<script>")
    tail_at = html.rfind(MAIN_SCRIPT_END)
    if head_at < 0 or tail_at < 0 or len(html) - tail_at > 300:
        raise SystemExit(f"{src}: unexpected layout, not a Pro-Abhyas task export")
    for name in ("function evalFinish(", "function evalScores(", "function evalLeave(", "function render("):
        if name not in html:
            raise SystemExit(f"{src}: missing {name}")
    tail = TAIL_HOOK.replace("__DEEPLINK_BASE__", json.dumps(deeplink_base))
    html = html[:tail_at] + tail + html[tail_at:]
    return html[:head_at] + HEAD_HOOK + html[head_at:]


def main() -> None:
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    deeplink_base, out_dir, sources = sys.argv[1], sys.argv[2], sys.argv[3:]
    os.makedirs(out_dir, exist_ok=True)
    for src in sources:
        out = os.path.join(out_dir, os.path.basename(src))
        with open(out, "w", encoding="utf-8") as f:
            f.write(build(src, deeplink_base))
        print(out)


if __name__ == "__main__":
    main()
