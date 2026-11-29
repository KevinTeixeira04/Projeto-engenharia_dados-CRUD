SELECT 'dim_departamento' AS tabela, count(*) AS linhas, 234 AS esperado FROM estrela.dim_departamento
UNION ALL SELECT 'dim_disciplina', count(*), 13002 FROM estrela.dim_disciplina
UNION ALL SELECT 'dim_professor',  count(*), 3243  FROM estrela.dim_professor
UNION ALL SELECT 'dim_semestre',   count(*), 29    FROM estrela.dim_semestre
UNION ALL SELECT 'fato_turma',     count(*), 92529 FROM estrela.fato_turma;

SELECT origem, count(*) AS linhas FROM estrela.fato_turma GROUP BY origem ORDER BY origem;

SELECT count(*) AS media_fora_de_0_10
  FROM estrela.fato_turma WHERE media_notas < 0 OR media_notas > 10;
SELECT count(*) AS aprov_mais_reprov_maior_que_matriculados
  FROM estrela.fato_turma
 WHERE COALESCE(num_aprovados,0) + COALESCE(num_reprovados,0) > num_matriculados;

SELECT origem,
       count(*)                                  AS linhas,
       count(media_notas)                        AS com_media,
       count(*) FILTER (WHERE media_notas IS NULL) AS sem_media
  FROM estrela.fato_turma GROUP BY origem ORDER BY origem;

SELECT s.ano,
       d.sigla,
       count(*)                AS linhas_turma_professor,
       sum(f.num_matriculados) AS matriculados
  FROM estrela.fato_turma f
  JOIN estrela.dim_semestre     s ON s.sk_semestre     = f.sk_semestre
  JOIN estrela.dim_departamento d ON d.sk_departamento = f.sk_departamento
 GROUP BY s.ano, d.sigla
 ORDER BY s.ano, matriculados DESC
 LIMIT 15;
