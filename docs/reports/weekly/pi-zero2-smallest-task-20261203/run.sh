cd ~/hrns-pi-check-20261203 && gcc -O2 -o m m.c || exit 1
for b in min std; do for f in list answer exec; do
 for i in $(seq 1 21); do W=$(mktemp -d); 
  if [ $f = list ]; then ./m ./hrns-$b --root $W --access hermetic --list-tools; else ./m ./hrns-$b --root $W --access hermetic --fixture $PWD/$f.json -p "Write hi to note.txt"; fi | sed "s/^/$b $f /"; rm -rf $W; done; done; done
