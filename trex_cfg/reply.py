import os
import random
from trex.astf.api import *


class Prof4:
    def get_profile(self, tunables=None, **kwargs):
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        pcap_path = os.environ.get("TREX_WEB_PCAP_PATH") or os.path.join(base_dir, "pcap_path")
        av_dir = os.path.join(pcap_path, "av")
        ips_dir = os.path.join(pcap_path, "ips")
        av_pcap_path_list = sorted(
            os.path.join(av_dir, f) for f in os.listdir(av_dir)
            if f.lower().endswith((".pcap", ".cap"))
        ) if os.path.isdir(av_dir) else []
        ips_pcap_path_list = sorted(
            os.path.join(ips_dir, f) for f in os.listdir(ips_dir)
            if f.lower().endswith((".pcap", ".cap"))
        ) if os.path.isdir(ips_dir) else []

        params = {}
        if isinstance(tunables, dict):
            params = {str(k): str(v).strip().strip('"\'') for k, v in tunables.items() if v is not None}
        elif isinstance(tunables, list):
            i = 0
            while i < len(tunables):
                item = str(tunables[i]).strip()
                if "=" in item:
                    for part in item.split(","):
                        if "=" in part:
                            k, v = part.split("=", 1)
                            params[k.strip().lstrip("-")] = v.strip().strip('"\'')
                    i += 1
                elif i + 1 < len(tunables):
                    params[item.lstrip("-")] = str(tunables[i + 1]).strip().strip('"\'')
                    i += 2
                else:
                    i += 1

        num_av = int(params.get("av_num") or 0)
        num_ips = int(params.get("ips_num") or 0)
        cps_num = float(params.get("cps") or 1)
        server_ip = params.get("server_ip") or "1.13.1.1 1.13.1.10"
        client_ip = params.get("client_ip") or "2.13.1.1 2.13.1.10"

        if num_av <= 0 and num_ips <= 0:
            raise ValueError("AV 包数量和 IPS 包数量不能同时为 0")

        if num_av > len(av_pcap_path_list):
            num_av = len(av_pcap_path_list)
        if num_ips > len(ips_pcap_path_list):
            num_ips = len(ips_pcap_path_list)

        new_av = random.sample(av_pcap_path_list, num_av) if num_av > 0 else []
        new_ips = random.sample(ips_pcap_path_list, num_ips) if num_ips > 0 else []
        cap_list = [ASTFCapInfo(file=f, cps=cps_num) for f in (new_av + new_ips)]

        return ASTFProfile(
            default_ip_gen=ASTFIPGen(
                dist_server=ASTFIPGenDist(ip_range=server_ip.split()),
                dist_client=ASTFIPGenDist(ip_range=client_ip.split()),
            ),
            cap_list=cap_list,
        )


def register():
    return Prof4()
