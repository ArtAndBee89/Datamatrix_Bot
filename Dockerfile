FROM python:3.10

RUN apt-get update
RUN apt-get install -y libdmtx0b libdmtx-dev python3-dev build-essential libffi-dev libssl-dev
    

WORKDIR /app

COPY . /app

RUN python3 -m pip install --upgrade pip
RUN python3 -m pip install -r requirements.txt

CMD ["python3", "bot.py"]