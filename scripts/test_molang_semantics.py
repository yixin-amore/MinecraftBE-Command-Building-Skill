import json
import unittest
from pathlib import Path
from molang_semantics import analyze_formula, describe_symbol


class MolangSemanticsTests(unittest.TestCase):
    def test_query_parsing_separate_from_runtime(self):
        baby = describe_symbol('query.is_baby', 'query')
        self.assertTrue(baby['parser_accepts'])
        self.assertIn('返回 0', baby['runtime_behavior'])
        self.assertFalse(describe_symbol('query.camera_rotation(0)', 'query')['parser_accepts'])
        self.assertIn('(tick-born)/20', describe_symbol('query.life_time', 'query')['runtime_behavior'])
        self.assertIn('null', describe_symbol('variable.attack_time', 'variable')['runtime_behavior'])

    def test_specific_variable_families(self):
        neck = describe_symbol('variable.neck_3_rotation_y', 'variable')
        self.assertIn('第 3 节 Y 旋转', neck['semantic'])
        tail = describe_symbol('variable.tail_12_position_z', 'variable')
        self.assertIn('第 12 节 Z 位移', tail['semantic'])
        hand = describe_symbol('variable.off_hand_first_person_rot_x', 'variable')
        self.assertIn('副手第一人称模型 X 旋转', hand['semantic'])
        self.assertFalse(hand['upstream_assignment_known'])
        self.assertIn('DERIVED', hand['certainty'])

    def test_bee_axis_amplitude_and_half_frequency(self):
        p = analyze_formula('[0, cos(q*343.774)*1.6, 0]', 'position', {'name': 'query.life_time'})
        r = analyze_formula('[0, 20*cos(q*343.774/2), 0]', 'rotation', {'name': 'query.life_time'})
        pw, rw = p['axes'][1]['oscillation'], r['axes'][1]['oscillation']
        self.assertEqual(pw['amplitude'], 1.6)
        self.assertEqual(rw['amplitude'], 20)
        self.assertEqual(pw['phase_coefficient_degrees_per_input_unit'], 2*rw['phase_coefficient_degrees_per_input_unit'])
        self.assertAlmostEqual(pw['period_in_input_units'], rw['period_in_input_units']/2)
        self.assertEqual(p['context_aliases']['q'], 'query.life_time')
        self.assertEqual(p['inputs'], ['query.life_time'])
        self.assertEqual(p['direct_inputs'], [])

    def test_blaze_horizontal_circle_and_vertical_bias(self):
        a = analyze_formula('[cos(q * -360)*9, 2+cos((q*20)*14.32), sin(q * -360)*9]', 'position', {'name': 'query.life_time'})
        self.assertEqual(a['geometries'][0]['radius_model_units'], 9)
        self.assertEqual(a['axes'][1]['oscillation']['bias'], 2)
        self.assertEqual(a['axes'][1]['oscillation']['amplitude'], 1)
        self.assertEqual(a['axes'][0]['oscillation']['period_in_input_units'], 1)

    def test_no_substring_trigonometry(self):
        a = analyze_formula('[variable.is_using_bow, variable.modified_bob_sin, variable.modified_bob_cos]', 'position')
        self.assertEqual(a['operations'], [])
        self.assertFalse(any('oscillation' in item for item in a['axes']))

    def test_fixed_phase_and_rotation_not_spatial_circle(self):
        a = analyze_formula('[cos(0),sin(30),cos(q*0)]', 'position')
        self.assertFalse(any('oscillation' in item for item in a['axes']))
        rotation = analyze_formula('[cos(q)*9,0,sin(q)*9]', 'rotation')
        self.assertEqual(rotation['geometries'], [])

    def test_quoted_function_text_and_mismatched_bracket(self):
        a = analyze_formula("[query.is_alive ? 'sin(30)' : 'cos(0)',0,0]", 'position')
        self.assertFalse(any(item['name'] in ('sin', 'cos') for item in a['operations']))
        self.assertEqual(analyze_formula('[1,2,3)', 'position')['axes'], [])

    def test_source_suspicions_not_repaired(self):
        text = '[q1,q2,0]\nq1 = query.camera_rotation(0)\nq1 = query.camera_rotation(1)'
        a = analyze_formula(text, 'rotation')
        self.assertTrue(any('重复赋值' in x for x in a['uncertainties']))
        self.assertTrue(any('returnlerp' in x for x in analyze_formula('[returnlerp(1,2,v),0,0]', 'rotation')['uncertainties']))
        self.assertTrue(any('JSON' in x for x in analyze_formula('{0:[1,2,3],1:[4,5,6]}', 'position')['uncertainties']))

    def test_raw_axis_kept_and_general_formula_not_guessed(self):
        a = analyze_formula('[0, v1*(sin(q*114.6*v2)+1)*1.12, 0]\nq=query.life_time\nv1=variable.agent.easein\nv2=variable.agent.movespeedscalar', 'position')
        self.assertEqual(a['axes'][1]['expression'], 'v1*(sin(q*114.6*v2)+1)*1.12')
        self.assertNotIn('oscillation', a['axes'][1])
        self.assertEqual(a['explicit_aliases']['v2'], 'variable.agent.movespeedscalar')
        self.assertEqual(a['context_aliases'], {})

    def test_keyframe_sides_and_inline_aliases_are_preserved(self):
        a = analyze_formula('{0.2:{post:[q*2,0,0],pre:[36,0,0]},1.8:[q+3,0,0]}q = query.key_frame_lerp_time', 'rotation')
        self.assertEqual(a['explicit_aliases'], {'q': 'query.key_frame_lerp_time'})
        self.assertEqual([(k['time_label'], k['side']) for k in a['keyframes']], [('0.2', 'post'), ('0.2', 'pre'), ('1.8', 'value')])
        self.assertEqual(a['keyframes'][0]['axes'][0]['linear']['scale'], 2)
        self.assertEqual(a['keyframes'][1]['axes'][0]['constant'], 36)
        self.assertEqual(a['keyframes'][2]['axes'][0]['linear']['bias'], 3)

    def test_all_source_symbols_have_individual_roles(self):
        catalog = json.loads((Path(__file__).resolve().parents[1]/'assets/molang-expression-catalog.json').read_text(encoding='utf-8'))
        symbols = {(r['kind'], r['name']) for r in catalog['records']}
        self.assertEqual(len(symbols), 307)
        descriptions = [describe_symbol(name, kind) for kind, name in symbols]
        self.assertFalse(any(x['semantic_group'].endswith('/unknown') for x in descriptions))
        # Some spelling variants intentionally refer to the same role; these
        # meaningful family descriptions are still substantially differentiated.
        self.assertGreater(len({x['semantic'] for x in descriptions}), 295)


if __name__ == '__main__':
    unittest.main()
