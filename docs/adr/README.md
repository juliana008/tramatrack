# Decisões de arquitetura (ADRs)

Cópia dos ADRs aprovados no documento do projeto:

- ADR 001: camadas com portas e adaptadores.
- ADR 002: SQLite na pasta de dados do usuário e cópia local dos gráficos, fora do repositório.
- ADR 003: gráfico em vetores compactos; cada marcação como evento.
- ADR 004: sem base de cores Anchor ou DMC no repositório, que é público. Os dados
  dos catálogos entram só no instalador, gerado no computador da autora
  (`--catalog` em `scripts/build_installer.py`), e nunca em commits, issues ou
  testes. O app instalado já mostra as linhas; um catálogo importado pela própria
  pessoa continua possível e substitui o da mesma marca. Sem os catálogos, o app
  compila e funciona, e a pessoa importa o seu. O instalador publicado nas
  Releases leva as listas e é gerado no computador da autora; os PDFs e as listas
  continuam fora do repositório, do CI, dos testes, das issues e dos pull requests.
  Gerar sem listas exige `--without-catalogs`. Ao atualizar, o instalador copia as
  listas já instaladas para `catalogs`, na pasta do programa: uma lista nova
  substitui a antiga da mesma marca, e uma versão sem listas não apaga as que a
  pessoa tem. (Atualizado na #182 e na #198.)
- ADR 005: PyInstaller em modo pasta com instalador; AppImage no Ubuntu depois do MVP.
