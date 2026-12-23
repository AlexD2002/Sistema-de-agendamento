-- Serviços iniciais. DO NOTHING: o app roda este arquivo a cada inicialização e,
-- antes, o DO UPDATE desfazia toda edição de nome/preço feita no painel.
INSERT INTO services (id, name, price, category, active) VALUES
    ('s1', 'Design personalizado', 50.00, 'sobrancelhas', TRUE),
    ('s2', 'Design personalizado + buço', 55.00, 'sobrancelhas', TRUE),
    ('s3', 'Design + henna', 55.00, 'sobrancelhas', TRUE),
    ('s4', 'Design + henna + buço', 60.00, 'sobrancelhas', TRUE),
    ('s5', 'Design + coloração', 55.00, 'sobrancelhas', TRUE),
    ('s6', 'Design + coloração + buço', 60.00, 'sobrancelhas', TRUE),
    ('s7', 'Buço', 25.00, 'epilacao', TRUE),
    ('s8', 'Epilação do nariz', 20.00, 'epilacao', TRUE),
    ('s9', 'Brow lamination', 100.00, 'sobrancelhas', TRUE),
    ('s10', 'Epilação facial completa', 80.00, 'epilacao', TRUE),
    ('s11', 'Calm face spa', 60.00, 'facial', TRUE),
    ('s12', 'Hidra care facial', 60.00, 'facial', TRUE)
ON CONFLICT (id) DO NOTHING;
