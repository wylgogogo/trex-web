import{c as R,d as te,D as se,o as oe,y as le,a as f,e as t,h as u,E as ae,F as I,z as O,b as U,v as d,f as T,g as F,k as V,t as _,r as g,G as j,C as z,s as C,I as re,q as y,A as ne,w as k,H as K}from"./index-FaiLss5B.js";import{i as pe}from"./index-BXBWTZL5.js";import{S as ie}from"./save-xnEFQOUz.js";import{P as ue,T as de}from"./trash-2-DGb61Iue.js";/**
 * @license lucide-vue-next v0.475.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const ce=R("ArrowDownIcon",[["path",{d:"M12 5v14",key:"s699le"}],["path",{d:"m19 12-7 7-7-7",key:"1idqje"}]]);/**
 * @license lucide-vue-next v0.475.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const me=R("ArrowUpIcon",[["path",{d:"m5 12 7-7 7 7",key:"hav0vg"}],["path",{d:"M12 19V5",key:"x0mq9r"}]]);/**
 * @license lucide-vue-next v0.475.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const ve=R("CopyIcon",[["rect",{width:"14",height:"14",x:"8",y:"8",rx:"2",ry:"2",key:"17jyea"}],["path",{d:"M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2",key:"zix9uf"}]]),_e={class:"space-y-6"},xe={class:"px-card p-4 flex flex-wrap items-center justify-between gap-3"},fe={class:"flex flex-wrap items-center gap-2"},ge=["value"],ye={class:"flex flex-wrap items-center gap-2"},be={class:"grid grid-cols-1 xl:grid-cols-12 gap-6"},we={class:"xl:col-span-4 space-y-5"},Te={class:"px-card"},Fe={class:"p-4 grid grid-cols-2 sm:grid-cols-3 gap-2"},he=["onClick"],Be={class:"px-card"},Se={class:"px-card-head"},$e={class:"px-tag px-tag-green"},Pe={class:"p-4 space-y-3 text-xs"},Ce={class:"grid grid-cols-2 gap-2.5"},ke={class:"px-inset p-2"},Ee={class:"xl:col-span-4 space-y-4"},Ae={class:"px-card"},Ne={class:"px-card-head"},De={class:"px-section-title"},qe={class:"p-4 space-y-2 max-h-72 overflow-y-auto"},Ie=["onClick"],Oe={class:"min-w-0"},Ue={class:"text-xs font-bold text-[#E6EDF3] truncate"},Ve={key:0,class:"text-[#39FF88]"},Re={class:"text-[11px] text-[#8B9BB4] font-mono"},Me={class:"flex items-center gap-1 shrink-0"},Je=["onClick"],Le=["onClick"],He=["onClick"],Ge=["onClick"],je={key:0,class:"px-card"},ze={class:"px-card-head"},Ke={class:"px-section-title"},We={class:"p-4 grid grid-cols-2 gap-2.5 text-xs"},Qe={class:"col-span-2"},Xe={class:"col-span-2"},Ye={class:"col-span-2"},Ze={class:"xl:col-span-4 px-card flex flex-col min-w-0"},et={class:"p-4 flex-1 flex flex-col"},tt={class:"flex-1 px-inset p-3 text-[11px] font-mono text-[#39FF88]/90 overflow-auto max-h-[640px]"},pt=te({__name:"AstfEditorView",setup(st){const{toast:x}=re(),E={http:{label:"HTTP",server_port:80,weight:40,cps:10,delay_us:0,request_payload:`GET /index.html HTTP/1.1\r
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
`,transport:"tcp"}},M=g([]),b=g(""),S=g("custom_mix.py"),$=g("SmartMixProfile"),A=g("demo.local"),h=g("1.0.0.0"),m=j({start:"16.0.0.1",end:"16.0.0.100"}),v=j({start:"48.0.0.1",end:"48.0.0.100"}),l=g([]),r=g(0),N=g(null);let w=null;const J=z(()=>Number(l.value.reduce((o,e)=>o+Number(e.cps||0),0).toFixed(4)));function D(o){const e=E[o]||E.http,s=l.value.length+1;return{id:`${o}_${Date.now()}_${s}`,protocol:o,name:`${e.label.split(" ")[0]}_${s}`,server_port:e.server_port,weight:e.weight,cps:e.cps,repeat:1,delay_us:e.delay_us,request_payload:e.request_payload,response_payload:e.response_payload}}function W(o){l.value.push(D(o)),r.value=l.value.length-1}function Q(o){l.value.splice(o,1),r.value>=l.value.length&&(r.value=Math.max(0,l.value.length-1))}function X(o){const e=l.value[o];e&&(l.value.splice(o+1,0,{...e,id:`${e.protocol}_${Date.now()}`,name:`${e.name}_copy`}),r.value=o+1)}function L(o,e){const s=o+e;if(s<0||s>=l.value.length)return;const n=[...l.value],[a]=n.splice(o,1);n.splice(s,0,a),l.value=n,r.value=s}const H=z(()=>{const o=($.value||"SmartMixProfile").replace(/[^A-Za-z0-9_]/g,"")||"SmartMixProfile",e={version:1,profile_name:o,default_host:A.value,ip_offset:h.value,client_range:[m.start,m.end],server_range:[v.start,v.end],astf_cps:J.value,flows:l.value.map(({id:a,...i})=>i)},s=l.value.map((a,i)=>{const p=JSON.stringify(a.request_payload||""),c=JSON.stringify(a.response_payload||""),B=Math.max(1,Number(a.repeat)||1),P=Math.max(0,Number(a.delay_us)||0);return a.protocol==="dns"?`    def create_flow_${i}(self, ip_gen):
        prog_c = ASTFProgram(udp=True)
        prog_s = ASTFProgram(udp=True)
        dns_query = bytes.fromhex("001c1234010000010000000000000464656d6f056c6f63616c0000010001")
        dns_response = bytes.fromhex("002c1234818000010001000000000464656d6f056c6f63616c0000010001c00c000100010000003c000401010101")
        for _ in range(${B}):
            prog_c.send_msg(dns_query)
            prog_s.recv_msg(1)
            ${P>0?`prog_s.delay(${P})`:"# no delay"}
            prog_s.send_msg(dns_response)
            prog_c.recv_msg(1)
        assoc = ASTFAssociationRule(port=${Number(a.server_port)||53})
        return ASTFTemplate(
            client_template=ASTFTCPClientTemplate(program=prog_c, ip_gen=ip_gen, port=${Number(a.server_port)||53}, cps=${Number(a.cps)||1}),
            server_template=ASTFTCPServerTemplate(program=prog_s, assoc=assoc),
            tg_name=${JSON.stringify(a.name||`Flow_${i+1}`)}
        )`:`    def create_flow_${i}(self, ip_gen):
        prog_c = ASTFProgram()
        prog_s = ASTFProgram()
        req = (${p}).encode("latin-1")
        resp = (${c}).encode("latin-1")
        for _ in range(${B}):
            if req:
                prog_c.send(req)
                prog_s.recv(len(req))
            ${P>0?`prog_s.delay(${P})`:"# no delay"}
            if resp:
                prog_s.send(resp)
                prog_c.recv(len(resp))
        assoc = ASTFAssociationRule(port=${Number(a.server_port)||80})
        return ASTFTemplate(
            client_template=ASTFTCPClientTemplate(program=prog_c, ip_gen=ip_gen, port=${Number(a.server_port)||80}, cps=${Number(a.cps)||1}),
            server_template=ASTFTCPServerTemplate(program=prog_s, assoc=assoc),
            tg_name=${JSON.stringify(a.name||`Flow_${i+1}`)}
        )`}),n=l.value.map((a,i)=>`            self.create_flow_${i}(ip_gen),`).join(`
`);return`from trex.astf.api import *
# TREX_WEB_ASTF_META: ${JSON.stringify(e)}
# 默认 Host: ${A.value}


class ${o}(object):
${s.join(`

`)}

    def get_profile(self, tunables=None, **kwargs):
        ip_gen = ASTFIPGen(
            dist_client=ASTFIPGenDist(ip_range=[${JSON.stringify(m.start)}, ${JSON.stringify(m.end)}], distribution="seq"),
            dist_server=ASTFIPGenDist(ip_range=[${JSON.stringify(v.start)}, ${JSON.stringify(v.end)}], distribution="seq"),
            global_cfg=ASTFIPGenGlobal(ip_offset=${JSON.stringify(h.value)}),
        )
        templates = [
${n}
        ]
        return ASTFProfile(default_ip_gen=ip_gen, templates=templates)


def register():
    return ${o}()
`});function G(){N.value&&(w||(w=pe(N.value)),w.setOption({backgroundColor:"#0A0E14",color:["#39FF88","#29D9FF","#FFD166","#FF4D6D","#6EE7B7","#7DD3FC"],tooltip:{trigger:"item",backgroundColor:"#11161F",borderColor:"#29D9FF",borderWidth:2,textStyle:{color:"#E6EDF3",fontFamily:"JetBrains Mono, monospace",fontSize:11},extraCssText:"border-radius: 0; box-shadow: 4px 4px 0 #05070A;"},series:[{type:"pie",radius:["42%","70%"],itemStyle:{borderColor:"#0A0E14",borderWidth:2},label:{color:"#E6EDF3",fontFamily:"JetBrains Mono, monospace",fontSize:10},data:l.value.map(o=>({name:o.name,value:Number(o.cps||o.weight||1)}))}]}))}se(l,async()=>{await K(),G()},{deep:!0});async function q(){const o=await C("/trex/config-files/astf?scope=customize");o.success&&(M.value=o.files)}async function Y(o){var e,s,n,a;if(o)try{const i=await C(`/trex/astf/profile?filename=${encodeURIComponent(o)}`);if(i.success&&i.metadata){const p=i.metadata;S.value=i.filename,p.profile_name&&($.value=p.profile_name),p.default_host&&(A.value=p.default_host),p.ip_offset&&(h.value=p.ip_offset),(e=p.client_range)!=null&&e[0]&&(m.start=p.client_range[0]),(s=p.client_range)!=null&&s[1]&&(m.end=p.client_range[1]),(n=p.server_range)!=null&&n[0]&&(v.start=p.server_range[0]),(a=p.server_range)!=null&&a[1]&&(v.end=p.server_range[1]),Array.isArray(p.flows)&&p.flows.length&&(l.value=p.flows.map((c,B)=>({id:`${c.protocol||"flow"}_${B}_${Date.now()}`,protocol:c.protocol||"http",name:c.name||`Flow_${B+1}`,server_port:Number(c.server_port||80),weight:Number(c.weight||10),cps:Number(c.cps||5),repeat:Number(c.repeat||1),delay_us:Number(c.delay_us||0),request_payload:c.request_payload||"",response_payload:c.response_payload||""})),r.value=0),x.success(`已加载自定义配置: ${i.filename}`)}}catch(i){x.error(i.message||"加载失败")}}async function Z(){if(!l.value.length){x.error("请至少添加一个业务流模板");return}try{const o=await C("/trex/astf/profile",{method:"POST",body:JSON.stringify({filename:S.value.trim(),content:H.value})});o.success?(x.success(o.message||"保存成功"),await q(),b.value=o.ref_name):x.error(o.error||"保存失败")}catch(o){x.error(o.message||"保存失败")}}async function ee(){if(b.value)try{const o=await C(`/trex/astf/profile?filename=${encodeURIComponent(b.value)}`,{method:"DELETE"});o.success?(x.success(o.message||"已删除"),b.value="",await q()):x.error(o.error||"删除失败")}catch(o){x.error(o.message||"删除失败")}}return oe(async()=>{l.value=[D("http"),D("dns")],await q(),await K(),G()}),le(()=>{w==null||w.dispose()}),(o,e)=>(y(),f("div",_e,[t("div",xe,[t("div",fe,[u(t("select",{"onUpdate:modelValue":e[0]||(e[0]=s=>b.value=s),onChange:e[1]||(e[1]=s=>Y(b.value)),class:"px-select px-3 py-2 text-xs"},[e[16]||(e[16]=t("option",{value:""},"-- 加载已有自定义配置 --",-1)),(y(!0),f(I,null,O(M.value,s=>(y(),f("option",{key:s.value,value:s.value},_(s.filename),9,ge))),128))],544),[[ae,b.value]]),b.value?(y(),f("button",{key:0,onClick:ee,class:"px-btn px-btn-red px-3 py-2 text-xs"}," [ 删除模板 ] ")):U("",!0)]),t("div",ye,[u(t("input",{"onUpdate:modelValue":e[2]||(e[2]=s=>S.value=s),type:"text",placeholder:"文件名.py_",class:"px-input px-3 py-2 text-xs"},null,512),[[d,S.value]]),t("button",{onClick:Z,class:"px-btn px-btn-green-solid px-4 py-2 text-xs"},[T(F(ie),{class:"w-3.5 h-3.5 px-icon"}),e[17]||(e[17]=V(" [ 保存模板 ] ",-1))])])]),t("div",be,[t("div",we,[t("div",Te,[e[18]||(e[18]=t("div",{class:"px-card-head"},[t("span",{class:"px-section-title"},"[ 协议模板库 ]"),t("span",{class:"px-tag px-tag-cyan"},"点击添加")],-1)),t("div",Fe,[(y(),f(I,null,O(E,(s,n)=>t("button",{key:n,type:"button",onClick:a=>W(String(n)),class:"px-btn py-2 px-1.5 text-[11px] whitespace-nowrap"},[T(F(ue),{class:"w-3 h-3 text-[#39FF88] px-icon shrink-0"}),V(" "+_(s.label.split(" ")[0]),1)],8,he)),64))])]),t("div",Be,[t("div",Se,[e[19]||(e[19]=t("span",{class:"px-section-title"},"[ 全局 IP 池配置 ]",-1)),t("span",$e,"总 CPS "+_(J.value),1)]),t("div",Pe,[t("div",Ce,[t("div",null,[e[20]||(e[20]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"模板类名 (Profile)",-1)),u(t("input",{"onUpdate:modelValue":e[3]||(e[3]=s=>$.value=s),class:"px-input w-full px-2.5 py-1.5"},null,512),[[d,$.value]])]),t("div",null,[e[21]||(e[21]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"IP 偏移步长",-1)),u(t("input",{"onUpdate:modelValue":e[4]||(e[4]=s=>h.value=s),class:"px-input w-full px-2.5 py-1.5"},null,512),[[d,h.value]])]),t("div",null,[e[22]||(e[22]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"客户端起始 IP",-1)),u(t("input",{"onUpdate:modelValue":e[5]||(e[5]=s=>m.start=s),class:"px-input w-full px-2.5 py-1.5"},null,512),[[d,m.start]])]),t("div",null,[e[23]||(e[23]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"客户端结束 IP",-1)),u(t("input",{"onUpdate:modelValue":e[6]||(e[6]=s=>m.end=s),class:"px-input w-full px-2.5 py-1.5"},null,512),[[d,m.end]])]),t("div",null,[e[24]||(e[24]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"服务端起始 IP",-1)),u(t("input",{"onUpdate:modelValue":e[7]||(e[7]=s=>v.start=s),class:"px-input w-full px-2.5 py-1.5"},null,512),[[d,v.start]])]),t("div",null,[e[25]||(e[25]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"服务端结束 IP",-1)),u(t("input",{"onUpdate:modelValue":e[8]||(e[8]=s=>v.end=s),class:"px-input w-full px-2.5 py-1.5"},null,512),[[d,v.end]])])]),t("div",ke,[t("div",{ref_key:"pieRef",ref:N,class:"w-full h-44"},null,512)])])])]),t("div",Ee,[t("div",Ae,[t("div",Ne,[t("span",De,"[ 业务流列表 ("+_(l.value.length)+") ]",1)]),t("div",qe,[(y(!0),f(I,null,O(l.value,(s,n)=>(y(),f("div",{key:s.id,onClick:a=>r.value=n,class:ne(["p-2.5 border-2 cursor-pointer flex items-center justify-between gap-2",r.value===n?"bg-[#103244] border-[#29D9FF]":"bg-[#0A0E14] border-[#232C3A] hover:border-[#4A5B73]"])},[t("div",Oe,[t("div",Ue,[r.value===n?(y(),f("span",Ve,"▶ ")):U("",!0),V(_(s.name),1)]),t("div",Re,_(s.protocol.toUpperCase())+" :"+_(s.server_port)+" · CPS "+_(s.cps),1)]),t("div",Me,[t("button",{type:"button",onClick:k(a=>L(n,-1),["stop"]),class:"p-1 text-[#8B9BB4] hover:text-[#E6EDF3] cursor-pointer"},[T(F(me),{class:"w-3.5 h-3.5 px-icon"})],8,Je),t("button",{type:"button",onClick:k(a=>L(n,1),["stop"]),class:"p-1 text-[#8B9BB4] hover:text-[#E6EDF3] cursor-pointer"},[T(F(ce),{class:"w-3.5 h-3.5 px-icon"})],8,Le),t("button",{type:"button",onClick:k(a=>X(n),["stop"]),class:"p-1 text-[#8B9BB4] hover:text-[#29D9FF] cursor-pointer"},[T(F(ve),{class:"w-3.5 h-3.5 px-icon"})],8,He),t("button",{type:"button",onClick:k(a=>Q(n),["stop"]),class:"p-1 text-[#8B9BB4] hover:text-[#FF4D6D] cursor-pointer"},[T(F(de),{class:"w-3.5 h-3.5 px-icon"})],8,Ge)])],10,Ie))),128))])]),l.value[r.value]?(y(),f("div",je,[t("div",ze,[t("span",Ke,"[ 编辑业务流 // "+_(l.value[r.value].name)+" ]",1)]),t("div",We,[t("div",null,[e[26]||(e[26]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"流名称",-1)),u(t("input",{"onUpdate:modelValue":e[9]||(e[9]=s=>l.value[r.value].name=s),class:"px-input w-full px-2.5 py-1.5"},null,512),[[d,l.value[r.value].name]])]),t("div",null,[e[27]||(e[27]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"目的端口",-1)),u(t("input",{"onUpdate:modelValue":e[10]||(e[10]=s=>l.value[r.value].server_port=s),type:"number",class:"px-input w-full px-2.5 py-1.5"},null,512),[[d,l.value[r.value].server_port,void 0,{number:!0}]])]),t("div",null,[e[28]||(e[28]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"新建速率 (CPS)",-1)),u(t("input",{"onUpdate:modelValue":e[11]||(e[11]=s=>l.value[r.value].cps=s),type:"number",step:"0.1",class:"px-input w-full px-2.5 py-1.5"},null,512),[[d,l.value[r.value].cps,void 0,{number:!0}]])]),t("div",null,[e[29]||(e[29]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"交互轮次",-1)),u(t("input",{"onUpdate:modelValue":e[12]||(e[12]=s=>l.value[r.value].repeat=s),type:"number",min:"1",class:"px-input w-full px-2.5 py-1.5"},null,512),[[d,l.value[r.value].repeat,void 0,{number:!0}]])]),t("div",Qe,[e[30]||(e[30]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"响应延迟 (us)",-1)),u(t("input",{"onUpdate:modelValue":e[13]||(e[13]=s=>l.value[r.value].delay_us=s),type:"number",min:"0",class:"px-input w-full px-2.5 py-1.5"},null,512),[[d,l.value[r.value].delay_us,void 0,{number:!0}]])]),t("div",Xe,[e[31]||(e[31]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"请求载荷",-1)),u(t("textarea",{"onUpdate:modelValue":e[14]||(e[14]=s=>l.value[r.value].request_payload=s),rows:"3",class:"px-textarea w-full px-2.5 py-1.5 text-xs"},null,512),[[d,l.value[r.value].request_payload]])]),t("div",Ye,[e[32]||(e[32]=t("label",{class:"block text-[#8B9BB4] font-mono mb-1"},"响应载荷",-1)),u(t("textarea",{"onUpdate:modelValue":e[15]||(e[15]=s=>l.value[r.value].response_payload=s),rows:"3",class:"px-textarea w-full px-2.5 py-1.5 text-xs"},null,512),[[d,l.value[r.value].response_payload]])])])])):U("",!0)]),t("div",Ze,[e[33]||(e[33]=t("div",{class:"px-card-head gap-2"},[t("span",{class:"px-section-title text-xs whitespace-nowrap"},"[ Python 模板源码预览 ]"),t("span",{class:"px-tag px-tag-green shrink-0"},"ASTF 源码")],-1)),t("div",et,[t("pre",tt,_(H.value),1)])])])]))}});export{pt as default};
