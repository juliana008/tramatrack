# TramaTrack

Acompanhe gráficos de ponto cruz no seu computador. Em desenvolvimento.

Licença: GNU AGPL-3.0 ou posterior.

## Instalador para Windows

Com o Inno Setup 6 instalado, no ambiente virtual:

```
pip install -e ".[build]"
python scripts/build_installer.py --catalog <anchor.pdf> --catalog <dmc.pdf>
```

Passe o PDF de cada marca de linha. Sem os PDFs, use `--without-catalogs`: o app
instalado começa sem catálogo de linhas e a pessoa importa o seu. Esse instalador
não deve ser publicado.

Os PDFs e o que é lido deles nunca entram no repositório (ADR 004).

O instalador fica em `dist/installer/`. Instalar e desinstalar não mexem nos
seus dados, que ficam em `%LOCALAPPDATA%\TramaTrack`.

O app procura versões novas nas Releases deste repositório e só abre um instalador
que confere com o SHA-256 informado pelo GitHub. O nome do arquivo publicado deve
continuar `TramaTrack-<versão>-instalador.exe`, e a tag, `v<versão>`. A versão fica
em `pyproject.toml` e em `src/tramatrack/__init__.py`.
