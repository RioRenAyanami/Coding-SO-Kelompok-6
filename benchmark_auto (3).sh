#!/bin/bash
# Kode 1. Otomatisasi beban kerja W1-W7 dan pemantauan sistem (benchmark_auto.sh)
# Cara pakai : sudo bash benchmark_auto.sh <KODE_SKENARIO>   contoh: sudo bash benchmark_auto.sh L1-VM

export LC_ALL=C S_TIME_FORMAT=ISO     # format angka dan jam seragam
ID="${1:?Tulis kode skenario, contoh: sudo bash benchmark_auto.sh L1-VM}"

# Pemeriksaan awal: harus root dan semua alat sudah terpasang
[ "$(id -u)" -eq 0 ] || { echo "Jalankan dengan sudo"; exit 1; }
for p in sysbench fio sar vmstat; do
  command -v "$p" > /dev/null || { echo "$p belum terpasang"; exit 1; }
done

OUT="./hasil/$ID"
mkdir -p "$OUT"
REP=5         # jumlah pengulangan
JEDA=60       # jeda antarpengulangan (detik)
DURASI=60     # lama setiap beban kerja (detik); W3 dibatasi ukuran data, bukan durasi
FIO="--size=2G --direct=1 --ioengine=libaio --runtime=$DURASI --time_based"
FIO="$FIO --filename=./fio_uji.dat --output-format=json"

bersihkan_cache() {
  sync; sh -c "echo 3 > /proc/sys/vm/drop_caches"; sleep 5
}

mulai_monitor() {     # $1 = kode beban kerja, $2 = pengulangan ke-
  sar -u -r 1 > "$OUT/$1_sar_run$2.txt" 2>&1 & PID_SAR=$!
  vmstat 1    > "$OUT/$1_vmstat_run$2.txt" 2>&1 & PID_VMSTAT=$!
}

henti_monitor() {
  # sar: INT supaya sempat menulis baris rata-rata
  kill -INT  "$PID_SAR"    2>/dev/null
  # vmstat: pakai TERM karena SIGINT diabaikan pada proses background
  kill -TERM "$PID_VMSTAT" 2>/dev/null
  sleep 1
  # pengaman: paksa berhenti jika masih hidup supaya skrip tidak menggantung
  kill -KILL "$PID_SAR" "$PID_VMSTAT" 2>/dev/null
  wait "$PID_SAR" "$PID_VMSTAT" 2>/dev/null
}

jalankan() {          # $1 = kode, $2 = pengulangan, sisanya = perintah
  local W=$1 R=$2; shift 2
  bersihkan_cache; mulai_monitor "$W" "$R"
  "$@" > "$OUT/${W}_run$R.txt"
  henti_monitor
}

# Berkas uji dibuat lebih dulu agar W4 pengulangan ke-1 tidak ikut
# mencatat proses penulisan berkas 2 GB
echo "Menyiapkan berkas uji fio 2 GB..."
fio --name=siapkan --rw=write --bs=1M --size=2G --direct=1 \
    --ioengine=libaio --filename=./fio_uji.dat > /dev/null

echo "Pemanasan (warm-up), hasil tidak dicatat..."
sysbench cpu --cpu-max-prime=20000 --threads=2 --time=15 run > /dev/null

for r in $(seq 1 $REP); do
  echo "=== $ID : pengulangan ke-$r dari $REP ==="
  jalankan W1 $r sysbench cpu --cpu-max-prime=20000 --threads=1 --time=$DURASI run
  jalankan W2 $r sysbench cpu --cpu-max-prime=20000 --threads=2 --time=$DURASI run
  jalankan W3 $r sysbench memory --memory-block-size=1M \
                 --memory-total-size=10G --threads=1 run
  jalankan W4 $r fio --name=W4 --rw=read  --bs=1M --iodepth=1 $FIO
  jalankan W5 $r fio --name=W5 --rw=write --bs=1M --iodepth=1 $FIO
  jalankan W6 $r fio --name=W6 --rw=randrw --rwmixread=70 --bs=4k --iodepth=32 $FIO

  # W7 (campuran): beban CPU W2 dan beban disk W6 dijalankan bersamaan
  bersihkan_cache; mulai_monitor W7 $r
  sysbench cpu --cpu-max-prime=20000 --threads=2 --time=$DURASI run \
           > "$OUT/W7_cpu_run$r.txt" &
  PC=$!
  fio --name=W7 --rw=randrw --rwmixread=70 --bs=4k --iodepth=32 $FIO \
      > "$OUT/W7_disk_run$r.txt"
  wait $PC; henti_monitor

  if [ "$r" -lt "$REP" ]; then
    echo "Jeda $JEDA detik (stabilisasi suhu)..."; sleep $JEDA
  fi
done
rm -f ./fio_uji.dat
chown -R "${SUDO_USER:-root}" ./hasil   # agar folder hasil bisa dibuka tanpa sudo
echo "Selesai. Semua hasil tersimpan di $OUT"
