from shortpipeline.scene3d.collision import project_collisions
from shortpipeline.scene3d.schema import load_project_data


def project(position, *, moves=(), props=(), solids=(), duration=2):
    return load_project_data({
        "version": 1, "fps": 30, "set": "sala", "duracao": duration,
        "personagens": [{"id": "p", "style": {"build": "regular"},
                         "posicao": position, "movimentos": list(moves)}],
        "objetos": list(props),
        "colisoes": list(solids),
        "cameras": [{"preset": "aberto", "inicio": 0, "fim": duration}],
    })


def hinge(end=-90):
    return {"id": "d", "modelo": "caixa", "dados": {"colisoes": [{"centro": [.44, 0, 1.03], "tamanho": [.88, .045, 2.06]}]}, "anexo": {"tipo": "marca", "posicao": [0, 0, 0]},
            "animacao": [{"tempo": 0, "rotacao_graus": [0, 0, 0]},
                        {"tempo": 1, "rotacao_graus": [0, 0, end]}]}


def test_swing_detects_mid_motion_collision_with_clear_endpoints():
    hits = project_collisions(project([.54, -.54, 0], props=[hinge()]))
    assert len(hits) == 1
    hit = hits[0]
    assert (hit.character, hit.obstacle) == ("p", "d")
    assert 0 < hit.start < .5 < hit.end < 1


def test_gap_is_safe_after_door_has_opened():
    move = {"inicio": 1.1, "fim": 1.9, "destino": [.61, .50, 0]}
    assert project_collisions(project([.61, -.90, 0], props=[hinge()], moves=[move])) == []


def test_moving_character_crosses_static_wall_and_moving_furniture():
    move = {"inicio": 0, "fim": 2, "destino": [1.0, 0, 0]}
    wall = {"id": "m", "centro": [0, 0, .8], "tamanho": [.08, .8, 1.6]}
    crate = {"id": "f", "modelo": "caixa", "anexo": {"tipo": "marca", "posicao": [.52, -.5, 0]},
             "animacao": [{"tempo": 0, "posicao": [.51, -.50, 0]},
                         {"tempo": 1.5, "posicao": [.51, 0, 0]}]}
    hits = project_collisions(project([-1.0, 0, 0], moves=[move], props=[crate], solids=[wall]))
    assert [hit.obstacle for hit in hits] == ["m", "f"]
    assert hits[0].start < 1 < hits[0].end
    assert hits[1].start < 1.5 < hits[1].end
