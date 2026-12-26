# TramaTrack

Acompanhe gráficos de ponto cruz no seu computador. Em desenvolvimento.

Licença: GNU AGPL-3.0 ou posterior.

## Instalador para Windows

Com o Inno Setup 6 instalado, no ambiente virtual:

```
pip install -e ".[build]"
python scripts/build_installer.py
```

O instalador fica em `dist/installer/`. Instalar e desinstalar não mexem nos
seus dados, que ficam em `%LOCALAPPDATA%\TramaTrack`.
