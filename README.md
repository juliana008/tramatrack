# TramaTrack

Acompanhe gráficos de ponto cruz no seu computador. Em desenvolvimento.

Licença: GNU AGPL-3.0 ou posterior.

## Instalador para Windows

Com o Inno Setup 6 instalado, no ambiente virtual:

```
pip install -e ".[build]"
python scripts/build_installer.py
```

Sem mais nada, o app instalado começa sem catálogo de linhas e a pessoa importa o
seu. Para incluir catálogos de linhas, passe o PDF de cada marca:

```
python scripts/build_installer.py --catalog <anchor.pdf> --catalog <dmc.pdf>
```

Os PDFs e o que é lido deles nunca entram no repositório (ADR 004).

O instalador fica em `dist/installer/`. Instalar e desinstalar não mexem nos
seus dados, que ficam em `%LOCALAPPDATA%\TramaTrack`.
