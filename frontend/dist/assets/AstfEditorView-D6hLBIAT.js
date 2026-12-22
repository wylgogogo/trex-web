import{c as X,d as le,D as ae,o as re,y as ne,a as f,e as t,h as u,E as pe,F as I,z as O,b as U,v as d,f as h,g as F,k as V,t as _,r as g,G as K,C as W,s as k,I as ie,q as y,A as ue,w as E,H as Q}from"./index-DSqYQ0Dq.js";import{i as de}from"./index-BXBWTZL5.js";import{S as ce}from"./save-3_6BNkRz.js";import{P as me,T as ve}from"./trash-2-Cih7xmR3.js";import{C as _e}from"./copy-CFmjJGmH.js";/**
 * @license lucide-vue-next v0.475.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const xe=X("ArrowDownIcon",[["path",{d:"M12 5v14",key:"s699le"}],["path",{d:"m19 12-7 7-7-7",key:"1idqje"}]]);/**
 * @license lucide-vue-next v0.475.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const fe=X("ArrowUpIcon",[["path",{d:"m5 12 7-7 7 7",key:"hav0vg"}],["path",{d:"M12 19V5",key:"x0mq9r"}]]),ge={class:"space-y-6"},ye={class:"px-card p-4 flex flex-wrap items-center justify-between gap-3"},be={class:"flex flex-wrap items-center gap-2"},we=["value"],he={class:"flex flex-wrap items-center gap-2"},Fe={class:"grid grid-cols-1 xl:grid-cols-12 gap-6"},Te={class:"xl:col-span-4 space-y-5"},Be={class:"px-card"},Se={class:"p-4 grid grid-cols-2 sm:grid-cols-3 gap-2"},$e=["onClick"],Pe={class:"px-card"},Ce={class:"px-card-head"},ke={class:"px-tag px-tag-green"},Ee={class:"p-4 space-y-3 text-xs"},Ae={class:"grid grid-cols-2 gap-2.5"},Ne={class:"px-inset p-2"},De={class:"xl:col-span-4 space-y-4"},Me={class:"px-card"},qe={class:"px-card-head"},Ie={class:"px-section-title"},Oe={class:"p-4 space-y-2 max-h-72 overflow-y-auto"},Ue=["onClick"],Ve={class:"min-w-0"},Re={class:"text-xs font-bold text-[#E6EDF3] truncate"},Je={key:0,class:"text-[#39FF88]"},Le={class:"text-[11px] text-[#8B9BB4] font-mono"},He={class:"flex items-center gap-1 shrink-0"},Ge=["onClick"],je=["onClick"],ze=["onClick"],Ke=["onClick"],We={key:0,class:"px-card"},Qe={class:"px-card-head"},Xe={class:"px-section-title"},Ye={class:"p-4 grid grid-cols-2 gap-2.5 text-xs"},Ze={class:"col-span-2"},et={class:"col-span-2"},tt={class:"col-span-2"},st={class:"xl:col-span-4 px-card flex flex-col min-w-0"},ot={class:"p-4 flex-1 flex flex-col"},lt={class:"flex-1 px-inset p-3 text-[11px] font-mono text-[#39FF88]/90 overflow-auto max-h-[640px]"},dt=le({__name:"AstfEditorView",setup(at){const{toast:x}=ie(),A={http:{label:"HTTP",server_port:80,weight:40,cps:10,delay_us:0,request_payload:`GET /index.html HTTP/1.1\r
Host: demo.local\r
User-Agent: TREX-WEB\r
\r
`,response_payload:`HTTP/1.1 200 OK\r
Content-Type: text/plain\r
Content-Length: 5\r
\r
hello`,transport:"tcp"},dns:{label:"DNS (UDP)",server_port:53,weight:10,cps:5,delay_us:0,request_payload:"",response_payload:"",transport:"udp"},mysql:{label:"MySQL",server_port:3306,weight:15,cps:6,delay_us:1e5,request_payload:`SELECT 1;
`,response_payload:"",transport:"tcp"},redis:{label:"Redis",server_port:6379,weight:12,cps:8,delay_us:5e4,request_payload:`*2\r
$3\r
GET\r
$6\r
user:1\r
`,response_payload:`$5\r
value\r
`,transport:"tcp"},postgres:{label:"PostgreSQL",server_port:5432,weight:12,cps:5,delay_us:9e4,request_payload:"Q\0\0\0SELECT 1;\0",response_payload:"C\0\0\0\rSELECT 1\0Z\0\0\0I",transport:"tcp"},smtp:{label:"SMTP",server_port:25,weight:10,cps:4,delay_us:12e4,request_payload:`EHLO demo.local\r
`,response_payload:`250 OK\r
`,transport:"tcp"},ftp:{label:"FTP",server_port:21,weight:10,cps:4,delay_us:12e4,request_payload:`RETR demo.txt\r
`,response_payload:`150 Opening BINARY mode data connection\r
226 Transfer complete\r
`,transport:"tcp"},sip:{label:"SIP",server_port:5060,weight:10,cps:4,delay_us:13e4,request_payload:`INVITE sip:user@demo.local SIP/2.0\r
Via: SIP/2.0/UDP demo.local\r
\r
`,response_payload:`SIP/2.0 200 OK\r
Via: SIP/2.0/UDP demo.local\r
\r
`,transport:"tcp"},pop3:{label:"POP3",server_port:110,weight:8,cps:3,delay_us:14e4,request_payload:`RETR 1\r
`,response_payload:`+OK 120 octets\r
hello from trex\r
.\r
`,transport:"tcp"},imap:{label:"IMAP",server_port:143,weight:8,cps:3,delay_us:14e4,request_payload:`a004 FETCH 1 BODY[]\r
`,response_payload:`a004 OK FETCH completed\r
`,transport:"tcp"},rtsp:{label:"RTSP",server_port:554,weight:8,cps:3,delay_us:16e4,request_payload:`DESCRIBE rtsp://demo.local/stream RTSP/1.0\r
\r
`,response_payload:`RTSP/1.0 200 OK\r
\r
`,transport:"tcp"}},R=g([]),b=g(""),S=g("custom_mix.py"),$=g("SmartMixProfile"),N=g("demo.local"),T=g("1.0.0.0"),m=K({start:"16.0.0.1",end:"16.0.0.100"}),v=K({start:"48.0.0.1",end:"48.0.0.100"}),l=g([]),a=g(0),D=g(null);let w=null;const J=W(()=>Number(l.value.reduce((o,e)=>o+Number(e.cps||0),0).toFixed(4)));function M(o){const e=A[o]||A.http,s=l.value.length+1;return{id:`${o}_${Date.now()}_${s}`,protocol:o,name:`${e.label.split(" ")[0]}_${s}`,server_port:e.server_port,weight:e.weight,cps:e.cps,repeat:1,delay_us:e.delay_us,request_payload:e.request_payload,response_payload:e.response_payload}}function Y(o){l.value.push(M(o)),a.value=l.value.length-1}function Z(o){l.value.splice(o,1),a.value>=l.value.length&&(a.value=Math.max(0,l.value.length-1))}function ee(o){const e=l.value[o];e&&(l.value.splice(o+1,0,{...e,id:`${e.protocol}_${Date.now()}`,name:`${e.name}_copy`}),a.value=o+1)}function L(o,e){const s=o+e;if(s<0||s>=l.value.length)return;const p=[...l.value],[r]=p.splice(o,1);p.splice(s,0,r),l.value=p,a.value=s}const H=W(()=>{const o=($.value||"SmartMixProfile").replace(/[^A-Za-z0-9_]/g,"")||"SmartMixProfile",e={version:1,profile_name:o,default_host:N.value,ip_offset:T.value,client_range:[m.start,m.end],server_range:[v.start,v.end],astf_cps:J.value,flows:l.value.map(({id:r,...n})=>({...n,server_port:Math.max(1,Math.min(65535,Math.round(Number(n.server_port)||(n.protocol==="dns"?53:80)))),repeat:Math.max(1,Math.round(Number(n.repeat)||1)),delay_us:Math.max(0,Math.round(Number(n.delay_us)||0)),cps:Math.max(.1,Number(n.cps)||1)}))},s=l.value.map((r,n)=>{const i=JSON.stringify(r.request_payload||""),c=JSON.stringify(r.response_payload||""),B=Math.max(1,Math.round(Number(r.repeat)||1)),P=Math.max(0,Math.round(Number(r.delay_us)||0)),j=r.protocol==="dns",C=Math.max(1,Math.min(65535,Math.round(Number(r.server_port)||(j?53:80)))),z=Math.max(.1,Number(r.cps)||1);return j?`    def create_flow_${n}(self, ip_gen):
        prog_c = ASTFProgram(stream=False)
        prog_s = ASTFProgram(stream=False)
        dns_query = bytes.fromhex("001c1234010000010000000000000464656d6f056c6f63616c0000010001")
        dns_response = bytes.fromhex("002c1234818000010001000000000464656d6f056c6f63616c0000010001c00c000100010000003c000401010101")
        for _ in range(${B}):
            prog_c.send_msg(dns_query)
            prog_s.recv_msg(1)
            ${P>0?`prog_s.delay(${P})`:"# no delay"}
            prog_s.send_msg(dns_response)
            prog_c.recv_msg(1)
        assoc = ASTFAssociationRule(port=${C})
        return ASTFTemplate(
            client_template=ASTFTCPClientTemplate(program=prog_c, ip_gen=ip_gen, port=${C}, cps=${z}),
            server_template=ASTFTCPServerTemplate(program=prog_s, assoc=assoc),
            tg_name=${JSON.stringify(r.name||`Flow_${n+1}`)}
        )`:`    def create_flow_${n}(self, ip_gen):
        prog_c = ASTFProgram()
        prog_s = ASTFProgram()
        req = (${i}).encode("latin-1")
        resp = (${c}).encode("latin-1")
        for _ in range(${B}):
            if req:
                prog_c.send(req)
                prog_s.recv(len(req))
            ${P>0?`prog_s.delay(${P})`:"# no delay"}
            if resp:
                prog_s.send(resp)
                prog_c.recv(len(resp))
        assoc = ASTFAssociationRule(port=${C})
        return ASTFTemplate(
            client_template=ASTFTCPClientTemplate(program=prog_c, ip_gen=ip_gen, port=${C}, cps=${z}),
            server_template=ASTFTCPServerTemplate(program=prog_s, assoc=assoc),
            tg_name=${JSON.stringify(r.name||`Flow_${n+1}`)}
        )`}),p=l.value.map((r,n)=>`            self.create_flow_${n}(ip_gen),`).join(`
`);return`from trex.astf.api import *
# TREX_WEB_ASTF_META: ${JSON.stringify(e)}
# 默认 Host: ${N.value}


class ${o}(object):
${s.join(`

`)}

    def get_profile(self, tunables=None, **kwargs):
        ip_gen = ASTFIPGen(
            dist_client=ASTFIPGenDist(ip_range=[${JSON.stringify(m.start)}, ${JSON.stringify(m.end)}], distribution="seq"),
            dist_server=ASTFIPGenDist(ip_range=[${JSON.stringify(v.start)}, ${JSON.stringify(v.end)}], distribution="seq"),
            glob=ASTFIPGenGlobal(ip_offset=${JSON.stringify(T.value)}),
        )
        templates = [
${p}
        ]
        return ASTFProfile(default_ip_gen=ip_gen, templates=templates)


def register():
    return ${o}()
`});function G(){D.value&&(w||(w=de(D.value)),w.setOption({backgroundColor:"#0A0E14",color:["#39FF88","#29D9FF","#FFD166","#FF4D6D","#6EE7B7","#7DD3FC"],tooltip:{trigger:"item",backgroundColor:"#11161F",borderColor:"#29D9FF",borderWidth:2,textStyle:{color:"#E6EDF3",fontFamily:"JetBrains Mono, monospace",fontSize:11},extraCssText:"border-radius: 0; box-shadow: 4px 4px 0 #05070A;"},series:[{type:"pie",radius:["42%","70%"],itemStyle:{borderColor:"#0A0E14",borderWidth:2},label:{color:"#E6EDF3",fontFamily:"JetBrains Mono, monospace",fontSize:10},data:l.value.map(o=>({name:o.name,value:Number(o.cps||o.weight||1)}))}]}))}ae(l,async()=>{await Q(),G()},{deep:!0});async function q(){const o=await k("/trex/config-files/astf?scope=customize");o.success&&(R.value=o.files)}async function te(o){var e,s,p,r;if(o)try{const n=await k(`/trex/astf/profile?filename=${encodeURIComponent(o)}`);if(n.success&&n.metadata){const i=n.metadata;S.value=n.filename,i.profile_name&&($.value=i.profile_name),i.default_host&&(N.value=i.default_host),i.ip_offset&&(T.value=i.ip_offset),(e=i.client_range)!=null&&e[0]&&(m.start=i.client_range[0]),(s=i.client_range)!=null&&s[1]&&(m.end=i.client_range[1]),(p=i.server_range)!=null&&p[0]&&(v.start=i.server_range[0]),(r=i.server_range)!=null&&r[1]&&(v.end=i.server_range[1]),Array.isArray(i.flows)&&i.flows.length&&(l.value=i.flows.map((c,B)=>({id:`${c.protocol||"flow"}_${B}_${Date.now()}`,protocol:c.protocol||"http",name:c.name||`Flow_${B+1}`,server_port:Number(c.server_port||80),weight:Number(c.weight||10),cps:Number(c.cps||5),repeat:Number(c.repeat||1),delay_us:Number(c.delay_us||0),request_payload:c.request_payload||"",response_payload:c.response_payload||""})),a.value=0),x.success(`已加载自定义配置: ${n.filename}`)}}catch(n){x.error(n.message||"加载失败")}}async function se(){if(!l.value.length){x.error("请至少添加一个业务流模板");return}try{const o=await k("/trex/astf/profile",{method:"POST",body:JSON.stringify({filename:S.value.trim(),content:H.value})});o.success?(x.success(o.message||"保存成功"),await q(),b.value=o.ref_name):x.error(o.error||"保存失败")}catch(o){x.error(o.message||"保存失败")}}async function oe(){if(b.value)try{const o=await k(`/trex/astf/profile?filename=${encodeURIComponent(b.value)}`,{method:"DELETE"});o.success?(x.success(o.message||"已删除"),b.value="",await q()):x.error(o.error||"删除失败")}catch(o){x.error(o.message||"删除失败")}}return re(async()=>{l.value=[M("http"),M("dns")],await q(),await Q(),G()}),ne(()=>{w==null||w.dispose()}),(o,e)=>(y(),f("div",ge,[t("div",ye,[t("div",be,[u(t("select",{"onUpdate:modelValue":e[0]||(e[0]=s=>b.value=s),onChange:e[1]||(e[1]=s=>te(b.value)),class:"px-select px-3 py-2 text-xs"},[e[16]||(e[16]=t("option",{value:""},"-- 加载已有自定义配置 --",-1)),(y(!0),f(I,null,O(R.value,s=>(y(),f("option",{key:s.value,value:s.value},_(s.filename),9,we))),128))],544),[[pe,b.value]]),b.value?(y(),f("button",{key:0,onClick:oe,class:"px-btn px-btn-red px-3 py-2 text-xs"}," [ 删除模板 ] ")):U("",!0)]),t("div",he,[u(t("input",{"onUpdate:modelValue":e[2]||(e[2]=s=>S.value=s),type:"text",placeholder:"文件名.py_",class:"px-input px-3 py-2 text-xs"},null,512),[[d,S.value]]),t("button",{onClick:se,class:"px-btn px-btn-green-solid px-4 py-2 text-xs"},[h(F(ce),{class:"w-3.5 h-3.5 px-icon"}),e[17]||(e[17]=V(" [ 保存模板 ] ",-1))])])]),t("div",Fe,[t("div",Te,[t("div",Be,[e[18]||(e[18]=t("div",{class:"px-card-head"},[t("span",{class:"px-section-title"},"[ 协议模板库 ]"),t("span",{class:"px-tag px-tag-cyan"},"点击添加")],-1)),t("div",Se,[(y(),f(I,null,O(A,(s,p)=>t("button",{key:p,type:"button",onClick:r=>Y(String(p)),class:"px-btn py-2 px-1.5 text-[11px] whitespace-nowrap"},[h(F(me),{class:"w-3 h-3 text-[#39FF88] px-icon shrink-0"}),V(" "+_(s.label.split(" ")[0]),1)],8,$e)),64))])]),t("div",Pe,[t("div",Ce,[e[19]||(e[19]=t("span",{class:"px-section-title"},"[ 全局 IP 池配置 ]",-1)),t("span",ke,"总 CPS "+_(J.value),1)]),t("div",Ee,[t("div",Ae,[t("div",null,[e[20]||(e[20]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"模板类名 (Profile)",-1)),u(t("input",{"onUpdate:modelValue":e[3]||(e[3]=s=>$.value=s),class:"px-input w-full px-2.5 py-1.5"},null,512),[[d,$.value]])]),t("div",null,[e[21]||(e[21]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"IP 偏移步长",-1)),u(t("input",{"onUpdate:modelValue":e[4]||(e[4]=s=>T.value=s),class:"px-input w-full px-2.5 py-1.5"},null,512),[[d,T.value]])]),t("div",null,[e[22]||(e[22]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"客户端起始 IP",-1)),u(t("input",{"onUpdate:modelValue":e[5]||(e[5]=s=>m.start=s),class:"px-input w-full px-2.5 py-1.5"},null,512),[[d,m.start]])]),t("div",null,[e[23]||(e[23]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"客户端结束 IP",-1)),u(t("input",{"onUpdate:modelValue":e[6]||(e[6]=s=>m.end=s),class:"px-input w-full px-2.5 py-1.5"},null,512),[[d,m.end]])]),t("div",null,[e[24]||(e[24]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"服务端起始 IP",-1)),u(t("input",{"onUpdate:modelValue":e[7]||(e[7]=s=>v.start=s),class:"px-input w-full px-2.5 py-1.5"},null,512),[[d,v.start]])]),t("div",null,[e[25]||(e[25]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"服务端结束 IP",-1)),u(t("input",{"onUpdate:modelValue":e[8]||(e[8]=s=>v.end=s),class:"px-input w-full px-2.5 py-1.5"},null,512),[[d,v.end]])])]),t("div",Ne,[t("div",{ref_key:"pieRef",ref:D,class:"w-full h-44"},null,512)])])])]),t("div",De,[t("div",Me,[t("div",qe,[t("span",Ie,"[ 业务流列表 ("+_(l.value.length)+") ]",1)]),t("div",Oe,[(y(!0),f(I,null,O(l.value,(s,p)=>(y(),f("div",{key:s.id,onClick:r=>a.value=p,class:ue(["p-2.5 border-2 cursor-pointer flex items-center justify-between gap-2",a.value===p?"bg-[#103244] border-[#29D9FF]":"bg-[#0A0E14] border-[#232C3A] hover:border-[#4A5B73]"])},[t("div",Ve,[t("div",Re,[a.value===p?(y(),f("span",Je,"▶ ")):U("",!0),V(_(s.name),1)]),t("div",Le,_(s.protocol.toUpperCase())+" :"+_(s.server_port)+" · CPS "+_(s.cps),1)]),t("div",He,[t("button",{type:"button",onClick:E(r=>L(p,-1),["stop"]),class:"p-1 text-[#8B9BB4] hover:text-[#E6EDF3] cursor-pointer"},[h(F(fe),{class:"w-3.5 h-3.5 px-icon"})],8,Ge),t("button",{type:"button",onClick:E(r=>L(p,1),["stop"]),class:"p-1 text-[#8B9BB4] hover:text-[#E6EDF3] cursor-pointer"},[h(F(xe),{class:"w-3.5 h-3.5 px-icon"})],8,je),t("button",{type:"button",onClick:E(r=>ee(p),["stop"]),class:"p-1 text-[#8B9BB4] hover:text-[#29D9FF] cursor-pointer"},[h(F(_e),{class:"w-3.5 h-3.5 px-icon"})],8,ze),t("button",{type:"button",onClick:E(r=>Z(p),["stop"]),class:"p-1 text-[#8B9BB4] hover:text-[#FF4D6D] cursor-pointer"},[h(F(ve),{class:"w-3.5 h-3.5 px-icon"})],8,Ke)])],10,Ue))),128))])]),l.value[a.value]?(y(),f("div",We,[t("div",Qe,[t("span",Xe,"[ 编辑业务流 // "+_(l.value[a.value].name)+" ]",1)]),t("div",Ye,[t("div",null,[e[26]||(e[26]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"流名称",-1)),u(t("input",{"onUpdate:modelValue":e[9]||(e[9]=s=>l.value[a.value].name=s),class:"px-input w-full px-2.5 py-1.5"},null,512),[[d,l.value[a.value].name]])]),t("div",null,[e[27]||(e[27]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"目的端口",-1)),u(t("input",{"onUpdate:modelValue":e[10]||(e[10]=s=>l.value[a.value].server_port=s),type:"number",class:"px-input w-full px-2.5 py-1.5"},null,512),[[d,l.value[a.value].server_port,void 0,{number:!0}]])]),t("div",null,[e[28]||(e[28]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"新建速率 (CPS)",-1)),u(t("input",{"onUpdate:modelValue":e[11]||(e[11]=s=>l.value[a.value].cps=s),type:"number",step:"0.1",class:"px-input w-full px-2.5 py-1.5"},null,512),[[d,l.value[a.value].cps,void 0,{number:!0}]])]),t("div",null,[e[29]||(e[29]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"交互轮次",-1)),u(t("input",{"onUpdate:modelValue":e[12]||(e[12]=s=>l.value[a.value].repeat=s),type:"number",min:"1",step:"1",class:"px-input w-full px-2.5 py-1.5"},null,512),[[d,l.value[a.value].repeat,void 0,{number:!0}]])]),t("div",Ze,[e[30]||(e[30]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"响应延迟 (us，整数，0=无延迟)",-1)),u(t("input",{"onUpdate:modelValue":e[13]||(e[13]=s=>l.value[a.value].delay_us=s),type:"number",min:"0",step:"1",class:"px-input w-full px-2.5 py-1.5"},null,512),[[d,l.value[a.value].delay_us,void 0,{number:!0}]])]),t("div",et,[e[31]||(e[31]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"请求载荷",-1)),u(t("textarea",{"onUpdate:modelValue":e[14]||(e[14]=s=>l.value[a.value].request_payload=s),rows:"3",class:"px-textarea w-full px-2.5 py-1.5 text-xs"},null,512),[[d,l.value[a.value].request_payload]])]),t("div",tt,[e[32]||(e[32]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"响应载荷",-1)),u(t("textarea",{"onUpdate:modelValue":e[15]||(e[15]=s=>l.value[a.value].response_payload=s),rows:"3",class:"px-textarea w-full px-2.5 py-1.5 text-xs"},null,512),[[d,l.value[a.value].response_payload]])])])])):U("",!0)]),t("div",st,[e[33]||(e[33]=t("div",{class:"px-card-head gap-2"},[t("span",{class:"px-section-title text-xs whitespace-nowrap"},"[ Python 模板源码预览 ]"),t("span",{class:"px-tag px-tag-green shrink-0"},"ASTF 源码")],-1)),t("div",ot,[t("pre",lt,_(H.value),1)])])])]))}});export{dt as default};
