"""Explicit candidate-formula arithmetic; results never assert equipment fitness."""
from decimal import Decimal
import re

REQUIRED={
 'API650_ONE_FOOT_PRODUCT':('D_m','H_m','G','Sd_MPa','CA_mm'),
 'API650_ONE_FOOT_HYDRO':('D_m','H_m','St_MPa'),
 'CR_LT':('t_initial_mm','t_current_mm','elapsed_years'),
 'CR_ST':('t_previous_mm','t_current_mm','elapsed_years'),
 'REMAINING_LIFE':('t_current_mm','t_required_mm','approved_governing_CR_mm_per_year'),
 'VIII_UG27_HOOP':('P_MPa','R_inside_mm','S_allow_MPa','E_joint'),
 'VIII_UG27_LONG':('P_MPa','R_inside_mm','S_allow_MPa','E_joint'),
 'VIII_UG32_ELLIP':('P_MPa','D_inside_mm','S_allow_MPa','E_joint'),
 'VIII_UG32_TORI':('P_MPa','L_inside_crown_mm','S_allow_MPa','E_joint'),
 'B31_3_304_1_2':('P_MPa','D_outside_mm','S_B313_MPa','E_quality','W_reduction','Y_coefficient'),
 'B31_4_403_2_1':('P_MPa','D_outside_mm','F_design','E_weld','SMYS_MPa'),
 'B31_8_841_1_1':('P_MPa','D_outside_mm','SMYS_MPa','F_class','E_weld','T_temp'),
 'API570_T_REQUIRED':('t_pressure_mm','t_structural_mm'),
}


# Display metadata shared by the guide and the saved calculation trace.
INPUT_DETAILS = {
    'P_MPa': ('P', 'Design pressure', 'MPa', 'Applicable design record or line list'),
    'D_outside_mm': ('D', 'Pipe outside diameter', 'mm', 'Drawing, documented dimension, or selected RP 574 size'),
    'D_inside_mm': ('D', 'Inside diameter', 'mm', 'Vessel drawing or documented inside dimension'),
    'R_inside_mm': ('R', 'Inside radius', 'mm', 'Half the documented inside diameter'),
    'L_inside_crown_mm': ('L', 'Inside crown radius', 'mm', 'Head drawing or documented inside geometry'),
    'S_allow_MPa': ('S', 'Allowable stress', 'MPa', 'II-D material, product form and temperature or reviewed stress record'),
    'S_B313_MPa': ('S', 'Basic allowable stress', 'MPa', 'B31.3 material, product form and temperature or reviewed stress record'),
    'E_joint': ('E', 'Joint efficiency', 'dimensionless', 'Applicable weld joint and examination records'),
    'E_quality': ('E', 'Pipe quality factor', 'dimensionless', 'Construction code and pipe manufacturing specification'),
    'W_reduction': ('W', 'Weld strength reduction factor', 'dimensionless', 'Construction code, material and design metal temperature'),
    'Y_coefficient': ('Y', 'Pressure thickness coefficient', 'dimensionless', 'Construction code, material and design metal temperature'),
    'SMYS_MPa': ('SMYS', 'Specified minimum yield strength', 'MPa', 'Material specification, grade and manufacturing form'),
    'E_weld': ('E', 'Pipeline weld factor', 'dimensionless', 'Pipe specification, manufacturing method and applicable code table'),
    'F_class': ('F', 'Gas pipeline design factor', 'dimensionless', 'Reviewed location class and design conditions'),
    'F_design': ('F', 'Liquid pipeline design factor', 'dimensionless', 'Reviewed pipeline design basis'),
    'T_temp': ('T', 'Gas pipeline temperature factor', 'dimensionless', 'Code table at design metal temperature or reviewed factor'),
    'D_m': ('D', 'Tank diameter', 'm', 'Tank drawing or documented dimension'),
    'H_m': ('H', 'Liquid height above course bottom', 'm', 'Design fill or hydrotest record, using the course datum'),
    'G': ('G', 'Product specific gravity', 'dimensionless', 'Product or design record'),
    'Sd_MPa': ('Sd', 'Product design allowable stress', 'MPa', 'Applicable plate material and product design case'),
    'St_MPa': ('St', 'Hydrotest allowable stress', 'MPa', 'Applicable plate material and hydrotest case'),
    'CA_mm': ('CA', 'Corrosion allowance', 'mm', 'Tank design record'),
    't_initial_mm': ('t_initial', 'Initial thickness', 'mm', 'Initial reading at the same physical location'),
    't_previous_mm': ('t_previous', 'Previous thickness', 'mm', 'Matched UT workbook cell'),
    't_current_mm': ('t_current', 'Current thickness', 'mm', 'Current UT workbook cell'),
    'elapsed_years': ('elapsed_years', 'Elapsed time', 'years', 'Derived from the two inspection dates'),
    't_required_mm': ('t_required', 'Governing required thickness', 'mm', 'Reviewed governing component minimum'),
    'approved_governing_CR_mm_per_year': ('CR', 'Adopted corrosion rate', 'mm/year', 'Reviewed history or documented adopted rate'),
    't_pressure_mm': ('t_pressure', 'Pressure thickness', 'mm', 'Applicable pressure calculation'),
    't_structural_mm': ('t_structural', 'Structural minimum', 'mm', 'Applicable code basis or engineering record'),
}


REFERENCES={
 'API650_ONE_FOOT_PRODUCT':'API 650 14th edition (2025), 5.6.3.1–2, SI product case',
 'API650_ONE_FOOT_HYDRO':'API 650 14th edition (2025), 5.6.3.1–2, SI hydrotest case',
 'CR_LT':'API 510 11th edition §7.1.1.1 / API 570 5th edition §7.1.2',
 'CR_ST':'API 510 11th edition §7.1.1.1 / API 570 5th edition §7.1.2',
 'REMAINING_LIFE':'API 510 11th edition §7.2.1 / API 570 5th edition §7.2',
 'API570_T_REQUIRED':'API 570 5th edition §7.6',
 'VIII_UG27_HOOP':'ASME VIII-1 2025 UG-27(c)(1)',
 'VIII_UG27_LONG':'ASME VIII-1 2025 UG-27(c)(2)',
 'VIII_UG32_ELLIP':'ASME VIII-1 2025 UG-32(c)',
 'VIII_UG32_TORI':'ASME VIII-1 2025 UG-32(d)',
 'B31_3_304_1_2':'ASME B31.3 2024 §304.1.2 equation 3a',
 'B31_4_403_2_1':'ASME B31.4 2025 §403.2.1',
 'B31_8_841_1_1':'ASME B31.8 2025 §841.1.1',
}
FORMULAS={
 'API650_ONE_FOOT_PRODUCT':'4.9*D*(H-0.3)*G/Sd + CA',
 'API650_ONE_FOOT_HYDRO':'4.9*D*(H-0.3)/St',
 'CR_LT':'(t_initial_mm - t_current_mm) / elapsed_years',
 'CR_ST':'(t_previous_mm - t_current_mm) / elapsed_years',
 'REMAINING_LIFE':'(t_current_mm - t_required_mm) / selected_governing_rate_mm_year',
 'API570_T_REQUIRED':'max(t_pressure_mm, t_structural_mm)',
 'VIII_UG27_HOOP':'P*R / (S*E - 0.6*P)',
 'VIII_UG27_LONG':'P*R / (2*S*E + 0.4*P)',
 'VIII_UG32_ELLIP':'P*D / (2*S*E - 0.2*P)',
 'VIII_UG32_TORI':'0.885*P*L / (S*E - 0.1*P)',
 'B31_3_304_1_2':'P*D / (2*(S*E*W + P*Y))',
 'B31_4_403_2_1':'P*D / (2*F*E*SMYS)',
 'B31_8_841_1_1':'P*D / (2*SMYS*F*E*T)',
}

def substitute_formula(check):
    symbols = {INPUT_DETAILS[key][0]: key for key in REQUIRED.get(check['rule'], ())}
    values = check.get('inputs', {})
    return re.sub(r'\b[A-Za-z_]+\b',
                  lambda match: str(values.get(symbols.get(match[0], match[0]), match[0])),
                  check['formula'])


def evaluate(rule, inputs):
    if rule not in REQUIRED: raise ValueError('Unsupported rule')
    missing=[k for k in REQUIRED[rule] if inputs.get(k) in (None,'')]
    result={'rule':rule,'version':'draft-0.1','status':'DRAFT / NOT VALIDATED','value':None,'issues':[],'source_reference':REFERENCES[rule],'formula':FORMULAS[rule],'unit':'mm/year' if rule.startswith('CR_') else ('years' if rule=='REMAINING_LIFE' else 'mm')}
    if missing: result['issues']=['Missing '+', '.join(missing)]; return result
    v={k:Decimal(str(inputs[k])) for k in REQUIRED[rule]}
    if any(not x.is_finite() for x in v.values()): raise ValueError('Inputs must be finite')
    if any(x<0 for k,x in v.items() if k!='approved_governing_CR_mm_per_year'): raise ValueError('Inputs must be nonnegative')
    d=Decimal; value=None
    def divide(a,b):
        if b<=0: raise ValueError('Denominator must be positive')
        return a/b
    if rule.startswith('CR_'):
        baseline=v['t_initial_mm'] if rule=='CR_LT' else v['t_previous_mm']
        value=divide(baseline-v['t_current_mm'],v['elapsed_years'])
        if value<=0: result['issues'].append('Nonpositive historical rate requires resolution')
    elif rule=='REMAINING_LIFE':
        rate=v['approved_governing_CR_mm_per_year']
        if rate<=0: result['issues'].append('RATE_UNRESOLVED')
        elif v['t_current_mm']<=v['t_required_mm']: result['issues'].append('BELOW_OR_AT_REQUIRED_THICKNESS')
        else: value=divide(v['t_current_mm']-v['t_required_mm'],rate)
    elif rule.startswith('API650_ONE_FOOT_'):
        if not 0 < v['D_m'] <= d('61'):
            raise ValueError('One-foot method requires a tank diameter above zero and at most 61 m')
        if v['H_m'] <= d('0.3'):
            raise ValueError('Liquid height above the course bottom must exceed 0.3 m')
        head_term = d('4.9') * v['D_m'] * (v['H_m'] - d('0.3'))
        if rule == 'API650_ONE_FOOT_PRODUCT':
            if v['G'] <= 0:
                raise ValueError('Product specific gravity must be positive')
            value = divide(head_term * v['G'], v['Sd_MPa']) + v['CA_mm']
        else:
            value = divide(head_term, v['St_MPa'])
        result['issues'].append('Shell-course candidate only; check both load cases, nominal plate minimum and other governing loads')
    elif rule=='API570_T_REQUIRED': value=max(v.values())
    else:
        if any(x<=0 for k,x in v.items() if k!='Y_coefficient'): raise ValueError('Geometry, pressure and factors must be positive')
        for key in ('E_joint','E_quality','W_reduction','E_weld','F_class','T_temp'):
            if key in v and v[key]>1: raise ValueError(key+' cannot exceed 1')
        if rule=='B31_4_403_2_1' and v['F_design']>d('.72'): raise ValueError('B31.4 design factor exceeds 0.72')
        if rule=='B31_3_304_1_2' and v['P_MPa']/(v['S_B313_MPa']*v['E_quality'])>d('.385'): raise ValueError('B31.3 pressure/stress domain requires special analysis')
        p=v['P_MPa']
        if rule=='VIII_UG27_HOOP': value=divide(p*v['R_inside_mm'],v['S_allow_MPa']*v['E_joint']-d('.6')*p)
        elif rule=='VIII_UG27_LONG': value=divide(p*v['R_inside_mm'],2*v['S_allow_MPa']*v['E_joint']+d('.4')*p)
        elif rule=='VIII_UG32_ELLIP': value=divide(p*v['D_inside_mm'],2*v['S_allow_MPa']*v['E_joint']-d('.2')*p)
        elif rule=='VIII_UG32_TORI': value=divide(d('.885')*p*v['L_inside_crown_mm'],v['S_allow_MPa']*v['E_joint']-d('.1')*p)
        elif rule=='B31_3_304_1_2': value=divide(p*v['D_outside_mm'],2*(v['S_B313_MPa']*v['E_quality']*v['W_reduction']+p*v['Y_coefficient']))
        elif rule=='B31_4_403_2_1': value=divide(p*v['D_outside_mm'],2*v['F_design']*v['E_weld']*v['SMYS_MPa'])
        elif rule=='B31_8_841_1_1': value=divide(p*v['D_outside_mm'],2*v['SMYS_MPa']*v['F_class']*v['E_weld']*v['T_temp'])
        if rule=='B31_3_304_1_2' and value>=v['D_outside_mm']/6: raise ValueError('B31.3 thickness domain requires special analysis')
        if rule=='VIII_UG27_HOOP' and value>v['R_inside_mm']/2 and p>d('.385')*v['S_allow_MPa']*v['E_joint']: raise ValueError('VIII shell thickness/pressure domain exceeded')
        if rule=='VIII_UG27_LONG' and value>v['R_inside_mm']/2 and p>d('1.25')*v['S_allow_MPa']*v['E_joint']: raise ValueError('VIII shell thickness/pressure domain exceeded')
        result['issues'].append('Candidate arithmetic only; applicability and other loads require verification')
    result['value']=str(value) if value is not None else None
    result['inputs']={k:str(x) for k,x in v.items()}
    return result
