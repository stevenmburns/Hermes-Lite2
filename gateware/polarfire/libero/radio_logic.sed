# Declare every untyped output of radio.v as logic. Several are driven from
# always blocks, which Quartus accepts on a net and Libero's parser does not;
# a logic port with one continuous driver is equally legal.
s/^output /output logic /
s/^output logic +(logic|reg|wire)\b/output \1/
