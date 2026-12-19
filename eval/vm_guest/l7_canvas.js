// One opaque, focusable surface. Only the page receives the seeded layout.
const canvas = document.querySelector("canvas"), ctx = canvas.getContext("2d");
const fill = (color, ...rect) => { ctx.fillStyle = color; ctx.fillRect(...rect); };
function label(text, x, y, size = 16) {
    ctx.fillStyle = "#fff";
    ctx.font = "bold " + size + "px system-ui";
    ctx.textAlign = "center";
    ctx.fillText(text, x, y);
}
canvas.focus();
window.addEventListener("focus", () => canvas.focus());
document.addEventListener("mousedown", e => {
    if (e.target !== canvas) post(["outside"]);
});
if (setup.target) {
    const [x, y, w, h] = setup.target;
    let box, start, applied = false;
    function draw() {
        fill("#f4e7cc", 0, 0, 440, 440);
        fill("#f1ae53", 0, 225, 440, 145);
        fill("#cb6350", 0, 285, 440, 85);
        fill("#1054b6", x, y, w, h);
        label("BLUE", x + w/2, y + h/2 + 6, 20);
        if (box) {
            ctx.strokeStyle = "#182a42";
            ctx.lineWidth = 3;
            ctx.strokeRect(...box);
            fill("#182a42", box[0]+box[2]-4, box[1]+box[3]/2-6, 9, 12);
        }
        fill("#184444", 0, 370, 440, 70);
        label(applied ? "Cropped" : "Apply crop", 220, 413, 20);
    }
    draw();
    canvas.onmousedown = e => {
        start = [e.offsetX, e.offsetY];
        if (applied || e.button !== 0) post(["invalid"]);
    };
    canvas.onmouseup = e => {
        if (!start) return post(["invalid"]);
        const [a,b] = start, u = e.offsetX, v = e.offsetY;
        start = null;
        if (b >= 370 && v >= 370 && box) {
            applied = true;
            post(["apply", ...box]);
        } else if (box && Math.abs(a-box[0]-box[2]) <= 10 &&
                   b >= box[1] && b <= box[1]+box[3] && u > a) {
            box[2] = u - box[0];
            post(["widen", ...box]);
        } else {
            box = [Math.min(a,u), Math.min(b,v), Math.abs(a-u), Math.abs(b-v)];
            post(["select", ...box]);
        }
        draw();
    };
    canvas.onkeydown = () => post(["invalid"]);
} else {
    // Number garden. Each advancing slide grows a new two in a seeded free cell.
    let board = setup.board.slice(), turns = 0, score = 0;
    function draw() {
        fill("#123a3a", 0, 0, 440, 440);
        label("Number garden   ·   " + score + " points   ·   Arrow keys", 220, 29);
        board.forEach((n,i) => {
            const x = 24 + i%4*99, y = 45 + Math.floor(i/4)*98;
            fill(n ? "hsl(" + (167 - 19*Math.log2(n)) + ",55%,34%)" : "#245353", x,y,93,91);
            if (n) label(n, x+46, y+56, 30);
        });
    }
    draw();
    canvas.onmousedown = () => post(["invalid"]);
    canvas.onkeydown = e => {
        e.preventDefault();
        const dir = e.key.replace(/^Arrow/, "").toLowerCase();
        if (e.repeat || !["left","right","up","down"].includes(dir)) return post(["invalid"]);
        const next = Array(16).fill(0);
        let points = 0;
        for (let i=0; i<4; i++) {
            const cells = [0,1,2,3].map(j => ["up","down"].includes(dir) ? j*4+i : i*4+j);
            if (["right","down"].includes(dir)) cells.reverse();
            const line = cells.map(k => board[k]).filter(Boolean);
            let n = 0;
            while (line.length) {
                let tile = line.shift();
                if (tile === line[0]) { tile += line.shift(); points += tile; }
                next[cells[n++]] = tile;
            }
        }
        if (next.every((n,i) => n === board[i])) return post(["invalid",dir]);
        turns++;
        const empty = next.flatMap((n,i) => n ? [] : [i]);
        next[empty[(setup.seed + turns*13) % empty.length]] = 2;
        score += points;
        board = next;
        draw();
        post(["move",dir,turns,score,...board]);
    };
}
