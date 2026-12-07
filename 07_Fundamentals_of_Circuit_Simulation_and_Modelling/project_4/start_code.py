!if [ -d /content/semiconductor-portfolio/.git ]; then git -C /content/semiconductor-portfolio pull --ff-only; else git clone https://github.com/Kwazy-Lemon/semiconductor-portfolio.git /content/semiconductor-portfolio; fi
%cd /content/semiconductor-portfolio/07_Fundamentals_of_Circuit_Simulation_and_Modelling/project_4
%run mna_hb.py circuits/parallel_diode_rc.cir --plot
