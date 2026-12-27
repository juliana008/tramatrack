# TramaTrack

**Acompanhe seus bordados em ponto cruz no computador.**

Quem borda a partir de um gráfico costuma riscar o papel para saber o que já fez,
contar quadradinhos à mão e adivinhar quantas meadas ainda precisa comprar. O
TramaTrack cuida disso: você importa o gráfico, marca os pontos conforme borda e
o app mostra quanto falta, de cada cor e do trabalho todo.

[**Baixar para Windows**](https://github.com/juliana008/tramatrack/releases)

![Tela de bordar, com parte da flor já marcada e o progresso de cada cor](docs/img/bordar.png)

## O que ele faz

### Importa o seu gráfico

- Aceita gráficos em **PDF, PNG ou JPG**.
- Encontra o grid e as cores sozinho, e você confere antes de criar o projeto.
- Em PDFs com legenda, aproveita os códigos das linhas.
- Permite juntar cores repetidas, renomear, trocar o símbolo e marcar o tecido.

![Conferência das cores encontradas no gráfico](docs/img/cores.png)

### Acompanha o bordado

- Marque um ponto ou uma área inteira, com desfazer e refazer.
- Veja só uma cor de cada vez, em cores, em símbolos ou no gráfico original.
- Acompanhe o histórico de sessões e a porcentagem concluída.

### Organiza os projetos

- Pastas, busca e lixeira.
- **Galeria** com as fotos dos bordados prontos.
- Backup de tudo em um único arquivo.

![Lista de projetos com o progresso de cada um](docs/img/projetos.png)

### Cuida das linhas

- Catálogos **Anchor** e **DMC** já incluídos no instalador, e outras marcas por
  CSV ou PDF.
- Sugere a linha mais parecida com cada cor.
- Guarda o seu estoque, estima as meadas de cada projeto e monta a **lista de
  compras** do que falta.

## Instalar

Funciona no **Windows 10 e 11**.

1. Abra as [Releases](https://github.com/juliana008/tramatrack/releases) e baixe o
   arquivo `TramaTrack-<versão>-instalador.exe` da versão mais recente.
2. Abra o arquivo. O instalador ainda não é assinado, então o Windows pode avisar
   que o editor é desconhecido: clique em **Mais informações** e em **Executar
   assim mesmo**.
3. Depois disso, o próprio app avisa quando houver versão nova.

O app está em fase de testes. Faça um backup em **Configurações** de vez em quando.

## Seus dados

Gráficos, projetos, progresso e fotos ficam **só no seu computador**, em
`%LOCALAPPDATA%\TramaTrack`. Atualizar ou desinstalar não apaga essa pasta. O app
usa a internet apenas para procurar e baixar versões novas no GitHub, sem enviar
dados dos seus projetos.

Use gráficos que você tem o direito de usar.

## Para quem desenvolve

Python 3.12, PySide6, SQLite, PyMuPDF e OpenCV, em camadas com portas e
adaptadores. As decisões de arquitetura estão em [docs/adr](docs/adr/README.md).

```
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
python -m tramatrack
pytest
```

### Gerar o instalador

Com o Inno Setup 6 instalado:

```
pip install -e ".[build]"
python scripts/build_installer.py --catalog <anchor.pdf> --catalog <dmc.pdf>
```

Passe o PDF de cada marca de linha. Os PDFs e o que é lido deles nunca entram no
repositório (ADR 004). Sem os PDFs, use `--without-catalogs`; esse instalador não
deve ser publicado.

O instalador fica em `dist/installer/`. O app só abre uma atualização que confere
com o SHA-256 informado pelo GitHub. O arquivo publicado deve se chamar
`TramaTrack-<versão>-instalador.exe`, com a tag `v<versão>`, e a versão fica em
`pyproject.toml` e em `src/tramatrack/__init__.py`.

## Licença

[GNU AGPL-3.0 ou posterior](LICENSE). Criado por Juliana
([juliana008](https://github.com/juliana008)).
