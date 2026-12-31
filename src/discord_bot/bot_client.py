from discord import (
    Client,
    Intents,
    Activity,
    ActivityType
)
from discord.ext import tasks
from time import sleep
from json import loads
from zoneinfo import ZoneInfo
from datetime import datetime
import socket, asyncio

from .ChatGemini import ChatGemini

class MyClient(Client):
    def __init__(self, TOKENFILE = "discord.token", configFile = "config.json",autorun = True):
        intents = Intents.all()
        intents.message_content = True
        super().__init__(intents=intents)

        with open(configFile, "r", encoding="UTF-8") as configFile:
            self.config = loads(configFile.read())
        
        self.weekdayName = ("月","火","水","木","金","土","日")

        while not self.check_network():
            sleep(5)

        with open(TOKENFILE, "r", encoding="UTF-8") as tokenFile:
            self.TOKEN = tokenFile.read().split("\n")[0]
        
        if autorun:
            self.run(self.TOKEN)
    
    def check_network(self, host="8.8.8.8", port=53, timeout=1):
        try:
            with socket.socket() as sock:
                sock.settimeout(timeout)
                sock.connect((host, port))
            return True
        except:
            return False
    
    async def send_message(self, text, channelID):
        channel = self.get_channel(channelID)               # サーバチャンネル用
        if channel is None:
            channel = await self.fetch_user(channelID)      # DM用

        if channel is not None:
            await channel.send(text)
    
    def send_discord(self, sendMessage, channelID):         # 別スレッドからの送信操作
        asyncio.run(self.send_message(sendMessage, channelID))

    def __str__(self):
        return f"{self.user.name} : {self.user.id}"
    
    async def on_ready(self): # 起動時に動作する処理
        if "adminID" in self.config:
            await self.send_message(f"ログインしました", self.config["adminID"])
            print(str(self))

        if "autoAllowChannel" in self.config:
            self.schedule.start(self.config["autoAllowChannel"])
        

    @tasks.loop(seconds=60) # 60秒に一回ループ
    async def schedule(self, channelList = [], tz = "Asia/Tokyo"):
        activity        = Activity(name="チャットメッセージ", type=ActivityType.watching)
        await self.change_presence(activity=activity)

        nowTZTime      = datetime.now(ZoneInfo(tz))
        nowTZdate      = f"{str(nowTZTime.month)}/{str(nowTZTime.day)}"
        nowTZWeekday   = self.weekdayName[nowTZTime.weekday()]
        nowTZHour      = nowTZTime.hour
        nowTZMinute    = nowTZTime.minute
        nowTZSecond    = nowTZTime.second
        sendText        = ""
        eventFlag       = 0

        if sendText != "":
            for channel in channelList:
                await self.send_message(sendText, channel["id"])
    
    async def on_message(self, message): # メッセージを受信
        self.message                = {}
        self.message["userName"]    = str(message.author)
        self.message["channelID"]   = message.channel.id

        if (
            message.author.bot or                       # メッセージ送信者がBotだった場合は無視する
            not message.content.startswith("#")         # 呼び出しコマンドではない場合は無視する
        ):  
            return
    
        await message.add_reaction("❤️")
        self.message["message"]     = str(message.content).lstrip().replace("#", "", 1).replace("\n","")
        with ChatGemini(
            model="gemini-3.5-flash-lite",
            option_gemini={"thinking_level": "medium"},
        ) as gemini: 
            msg = gemini.ask(self.message["message"])
        await self.send_message(msg, self.message["channelID"])