"""真实状态录像的演示渲染器；输出明确标记为自动演示，不冒充桌面录屏。"""
import argparse
import json
import math
from pathlib import Path
import subprocess
import wave
from PIL import Image,ImageDraw,ImageFont

ROOT = Path(__file__).resolve().parents[1]


def font(size,bold=False,mono=False):
    file = "consola.ttf" if mono else "msyhbd.ttc" if bold else "msyh.ttc"
    return ImageFont.truetype(str(Path("C:/Windows/Fonts")/file),size)


def paragraph(draw,xy,text,face,width,color="#253039",spacing=7):
    x,y = xy
    current = ""
    for char in text+"\n":
        if char == "\n" or draw.textlength(current+char,font=face) > width:
            draw.text((x,y),current,font=face,fill=color)
            y += face.size+spacing
            current = "" if char == "\n" else char
        else:
            current += char
    return y


def render(chapter,index,event,progress=0):
    image = Image.new("RGB",(1280,720),"#f5f3ed")
    draw = ImageDraw.Draw(image)
    draw.text((36,20),"棋类对战平台",font=font(30,True),fill="#203540")
    draw.text((910,28),"连牛 2026214251 · 第二阶段",font=font(18),fill="#657077")
    draw.text((36,71),f"{index+1:02}  {chapter['title']}",font=font(25,True),fill="#232b31")
    state = event["state"]
    session = state["session"]
    config = session["config"] if session else {"kind":"reversi","size":8}
    position = session["position"] if session else None
    size,reversi = config["size"],config["kind"] == "reversi"
    draw.rectangle((36,124,666,664),fill="#3f8265" if reversi else "#dfc69b")
    left,top,side = 112,180,438
    step = side/(size if reversi else size-1)
    for i in range(size+1 if reversi else size):
        x,y = left+i*step,top+i*step
        color = "#285d45" if reversi else "#78603c"
        draw.line((left,y,left+side,y),fill=color,width=1)
        draw.line((x,top,x,top+side),fill=color,width=1)
    radius = min(step*.4,27)
    for i in range(size):
        offset = .5 if reversi else 0
        draw.text((left+(i+offset)*step-6,top-48),str(i+1),font=font(16,mono=True),fill="#faf6e7" if reversi else "#51412b")
        draw.text((left-52,top+(i+offset)*step-9),str(i+1),font=font(16,mono=True),fill="#faf6e7" if reversi else "#51412b")
    if position:
        for i,color in enumerate(position["board"]):
            if not color:
                continue
            row,col = divmod(i,size)
            offset = .5 if reversi else 0
            x,y = left+(col+offset)*step,top+(row+offset)*step
            draw.ellipse((x-radius+2,y-radius+3,x+radius+2,y+radius+3),fill="#32664e" if reversi else "#ac946c")
            draw.ellipse((x-radius,y-radius,x+radius,y+radius),fill="#222930" if color == 1 else "#fffdf5",outline="#11161b" if color == 1 else "#a6aaa2",width=2)
            if position["last_move"] == [row+1,col+1]:
                draw.ellipse((x-4,y-4,x+4,y+4),fill="#ec9955")
    else:
        draw.text((210,365),"登录并选择对局",font=font(28,True),fill="#f7f3e6")
    x = 706
    y = paragraph(draw,(x,129),chapter["note"],font(20),528,spacing=9)
    y += 14
    command = event["command"]+("（密码已隐藏）" if event.get("secret_input") else "")
    y = paragraph(draw,(x,y),command,font(21,True),528,"#1d5068")
    y += 13
    y = paragraph(draw,(x,y),event["feedback"],font(18),528,"#934533" if not event["ok"] else "#1f5d4b",spacing=6)
    y += 12
    if session:
        titles = {"gomoku":"五子棋","go":"围棋","reversi":"黑白棋"}
        label = "已结束" if position["outcome"] else "轮到"+("黑方" if position["turn"] == 1 else "白方")
        y = paragraph(draw,(x,y),f"{titles[config['kind']]} {size}×{size} · {label}",font(20,True),528)
    for color,player in enumerate(state["players"],1):
        line = ("黑方" if color == 1 else "白方")+"："+player["label"]
        if player["games"] is not None:
            line += f" · 对局{player['games']} / 胜{player['wins']}"
        y = paragraph(draw,(x,y+4),line,font(17),528,"#5b666d",spacing=5)
    if state["replay"]:
        replay = state["replay"]
        y = paragraph(draw,(x,y+10),f"只读回放 {replay['index']}/{replay['last']}",font(18,True),528,"#286a69")
    if index == 4:
        paragraph(draw,(x,min(y+12,560)),"固定换色测试：L2胜L1 28/32\n三级MCTS胜二级 31/32",font(18),528,"#245849")
    elif index == 6:
        paragraph(draw,(x,min(y+12,560)),f"真实独立客户端 · 同步版本 {event.get('network_revision',0)}\n最终棋盘哈希一致",font(18),528,"#245849")
    elif index == 7:
        paragraph(draw,(x,min(y+10,550)),"115项测试，两种Python版本通过\n附加题：MCTS + 局域网对战",font(18),528,"#245849")
    draw.rectangle((36,674,1244,677),fill="#d9dcd7")
    draw.rectangle((36,674,36+int(1208*progress),677),fill="#587b83")
    draw.text((36,685),"自动演示：真实客户端/后端与独立网络进程状态；非人工桌面录屏。完整测试、棋谱和源码一并提供。",font=font(15),fill="#5d676d")
    return image


def build(ffmpeg,voices):
    chapters = json.loads((ROOT/"media/demo_chapters.json").read_text(encoding="utf-8"))
    events = json.loads((ROOT/"results/demo_trace.json").read_text(encoding="utf-8"))
    fps,frames,parts,timeline = 10,[],[],[]
    params = None
    for index,chapter in enumerate(chapters):
        own = [e for e in events if e["chapter"] == index]
        with wave.open(str(voices/f"chapter_{index+1}.wav"),"rb") as stream:
            params = params or stream.getparams()
            assert params[:3] == stream.getparams()[:3]
            voice = stream.readframes(stream.getnframes())
            seconds = stream.getnframes()/stream.getframerate()
        dwell = max(1,round(chapter["dwell"]*fps))
        total = max(20+len(own)*dwell+30,math.ceil((seconds+2)*fps))
        start = sum(frame[3] for frame in frames)
        frames.append((index,chapter,own[0],20))
        for event in own:
            frames.append((index,chapter,event,dwell))
        frames.append((index,chapter,own[-1],total-20-len(own)*dwell))
        voice = bytes(int(params.framerate*.5)*params.sampwidth*params.nchannels)+voice
        target = round(total/fps*params.framerate)*params.sampwidth*params.nchannels
        assert len(voice) <= target
        parts.append(voice+bytes(target-len(voice)))
        timeline.append({"chapter":index+1,"title":chapter["title"],"start":start/fps,"end":(start+total)/fps,
                         "commands":len(own),"narration_seconds":seconds})
    count = sum(frame[3] for frame in frames)
    assert count/fps <= 300,count/fps
    with wave.open(str(voices/"full.wav"),"wb") as stream:
        stream.setparams(params)
        stream.writeframes(b"".join(parts))
    output = ROOT/"media/第二阶段演示.mp4"
    arguments = [str(ffmpeg),"-y","-f","rawvideo","-pixel_format","rgb24","-video_size","1280x720","-framerate",str(fps),"-i","pipe:0",
      "-i",str(voices/"full.wav"),"-c:v","libx264","-preset","veryfast","-crf","22","-pix_fmt","yuv420p","-c:a","aac","-b:a","96k","-movflags","+faststart","-shortest",str(output)]
    with (voices/"encode.log").open("wb") as log:
        process = subprocess.Popen(arguments,stdin=subprocess.PIPE,stdout=log,stderr=log)
        number = 0
        try:
            for index,chapter,event,repeats in frames:
                data = render(chapter,index,event,number/count).tobytes()
                for _ in range(repeats):
                    process.stdin.write(data)
                number += repeats
            process.stdin.close()
            assert process.wait() == 0
        finally:
            if process.poll() is None:
                process.terminate()
    for index in [0,1,4,6,7]:
        own = [e for e in events if e["chapter"] == index]
        event = own[-2] if index == 0 else own[-1]
        render(chapters[index],index,event,1).save(ROOT/f"media/demo_frame_{index+1}.png")
    metadata = {"duration_seconds":count/fps,"fps":fps,"resolution":[1280,720],"frames":count,
                "video_codec":"H.264","audio_codec":"AAC","voice":"offline Microsoft Huihui generic TTS",
                "capture_type":"automatic rendering from actual backend and independent TCP process traces; not desktop capture",
                "uploaded_by_agent":False,"chapters":timeline}
    (ROOT/"media/video_metadata.json").write_text(json.dumps(metadata,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (ROOT/"media/配音稿.txt").write_text("\n\n".join(f"{i+1}. {c['title']}\n{c['speech']}" for i,c in enumerate(chapters)),encoding="utf-8")
    print(json.dumps(metadata,ensure_ascii=False,indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ffmpeg",type=Path,required=True)
    parser.add_argument("--voices",type=Path,required=True)
    args = parser.parse_args()
    build(args.ffmpeg,args.voices)
