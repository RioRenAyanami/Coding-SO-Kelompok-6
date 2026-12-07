# Kode 2. Pengolahan hasil beban kerja W1-W7 (analisis_perbandingan.py)
# Cara pakai: python3 analisis_perbandingan.py hasil   (folder berisi L1-Host, L1-VM, dst.)
import csv, json, re, sys
from pathlib import Path

BASE = Path(sys.argv[1] if len(sys.argv) > 1 else "hasil")
LAPTOP, REP = ["L1", "L2", "L3"], 5

# ---- Membaca nilai kinerja dari berkas hasil (Persamaan 1 dan 2) ----
def sb_eps(f):                                    # sysbench cpu  -> events/s
    return float(re.search(r"events per second:\s*([\d.]+)", f.read_text()).group(1))
def sb_mib(f):                                    # sysbench memory -> MiB/s
    return float(re.search(r"\(([\d.]+) MiB/sec\)", f.read_text()).group(1))
def fio(f):
    t = f.read_text()
    return json.loads(t[t.find("{"):])["jobs"][0]
def fio_rd(f): return fio(f)["read"]["bw_bytes"] / 1e6     # MB/s
def fio_wr(f): return fio(f)["write"]["bw_bytes"] / 1e6    # MB/s
def fio_io(f):                                              # IOPS baca + tulis
    j = fio(f)
    return j["read"]["iops"] + j["write"]["iops"]

BEBAN = {  # kode: (nama beban kerja, awalan berkas, fungsi baca, satuan)
    "W1":  ("CPU 1 thread",           "W1",      sb_eps, "events/s"),
    "W2":  ("CPU 2 thread",           "W2",      sb_eps, "events/s"),
    "W3":  ("Memori RAM",             "W3",      sb_mib, "MiB/s"),
    "W4":  ("Disk baca sekuensial",   "W4",      fio_rd, "MB/s"),
    "W5":  ("Disk tulis sekuensial",  "W5",      fio_wr, "MB/s"),
    "W6":  ("Disk acak 4K",           "W6",      fio_io, "IOPS"),
    "W7c": ("Campuran - bagian CPU",  "W7_cpu",  sb_eps, "events/s"),
    "W7d": ("Campuran - bagian disk", "W7_disk", fio_io, "IOPS"),
}

# ---- Rumus statistik (Persamaan 3-9) ----
def rata(x):         return sum(x) / len(x)                          # (3)
def sbaku(x):                                                        # (4)
    m = rata(x)
    return (sum((v - m) ** 2 for v in x) / (len(x) - 1)) ** 0.5
def cv(x):           return sbaku(x) / rata(x) * 100                 # (5)
def overhead(h, v):  return (h - v) / h * 100                        # (6)
def efisiensi(h, v): return v / h * 100                              # (7)
def util_cpu(f):                                                     # (8)
    idle = [float(b.split()[-1]) for b in f.read_text().splitlines()
            if len(b.split()) > 7 and b.split()[1] == "all"
            and not b.startswith("Average")]
    return rata([100 - i for i in idle]) if idle else float("nan")
def rasio(p, p_l1):  return p / p_l1                                 # (9)

def kumpulkan(skenario, awalan, fungsi):
    d = BASE / skenario
    berkas = [d / f"{awalan}_run{r}.txt" for r in range(1, REP + 1)]
    return [fungsi(f) for f in berkas if f.exists()]

# ---- Perhitungan untuk setiap beban kerja dan setiap laptop ----
baris = []
for kode, (nama, awalan, fungsi, satuan) in BEBAN.items():
    vm_l1 = None
    for L in LAPTOP:
        host = kumpulkan(f"{L}-Host", awalan, fungsi)
        vm = kumpulkan(f"{L}-VM", awalan, fungsi)
        if len(vm) < 2:
            continue                              # VM laptop ini belum diuji
        ada_host = len(host) >= 2                 # tes host boleh belum ada
        mh, mv = (rata(host) if ada_host else None), rata(vm)
        if L == "L1":
            vm_l1 = mv
        logsar = sorted((BASE / f"{L}-VM").glob(f"{kode[:2]}_sar_run*.txt"))
        baris.append({
            "Beban": kode, "Nama": nama, "Laptop": L, "Satuan": satuan,
            "Host_rata": round(mh, 2) if ada_host else "-",
            "Host_sd": round(sbaku(host), 2) if ada_host else "-",
            "VM_rata": round(mv, 2), "VM_sd": round(sbaku(vm), 2),
            "Overhead_%": round(overhead(mh, mv), 2) if ada_host else "-",
            "Efisiensi_%": round(efisiensi(mh, mv), 2) if ada_host else "-",
            "CV_VM_%": round(cv(vm), 2),
            "Stabil": "Ya" if cv(vm) < 5 else "Tidak",
            "UtilCPU_VM_%": round(rata([util_cpu(f) for f in logsar]), 2)
                            if logsar else "",
            "Rasio_thd_L1": round(rasio(mv, vm_l1), 2) if vm_l1 else "",
        })

# ---- Menampilkan dan menyimpan hasil ----
print(f"{'Beban':<6}{'Lap':<4}{'Host':>11}{'VM':>11}{'Ovh%':>8}{'Efs%':>8}{'CV%':>7}")
for b in baris:
    print(f"{b['Beban']:<6}{b['Laptop']:<4}{b['Host_rata']:>11}{b['VM_rata']:>11}"
          f"{b['Overhead_%']:>8}{b['Efisiensi_%']:>8}{b['CV_VM_%']:>7}  {b['Satuan']}")
if baris:
    with open("ringkasan_hasil.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=baris[0].keys())
        w.writeheader()
        w.writerows(baris)
    print("Ringkasan tersimpan di ringkasan_hasil.csv (untuk mengisi Tabel 4-8).")
else:
    print(f"Belum ada data. Pastikan file hasil ada di subfolder {BASE}/L1-VM (atau L2-VM, L3-VM).")
